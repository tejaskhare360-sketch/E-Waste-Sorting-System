"""Check logical bin consistency and the controller's in-process simulation."""

import pytest

from backend.app.constants import BIN_INDEX_BY_CATEGORY, WASTE_CATEGORIES
from edge.bin_layout import BIN_CATEGORIES, TRAINED_CATEGORIES, bin_index_for_category
from edge.controller import Esp32Controller
from edge.controller.client import CommandRejected, validate_command


def test_category_order_matches_backend():
    assert BIN_CATEGORIES == WASTE_CATEGORIES
    assert TRAINED_CATEGORIES == BIN_CATEGORIES[:5]
    assert BIN_CATEGORIES[5] == "Others"
    assert [bin_index_for_category(name) for name in BIN_CATEGORIES] == list(range(6))
    assert BIN_INDEX_BY_CATEGORY == {name: i for i, name in enumerate(BIN_CATEGORIES)}
    with pytest.raises(ValueError):
        bin_index_for_category("Unknown")


@pytest.mark.parametrize("index", [-1, 6, True, "0"])
def test_invalid_bin_rejected_before_transport(index):
    with pytest.raises(ValueError):
        validate_command("carousel.bin", {"bin": index})


def test_bin_selection_in_mock_only():
    with Esp32Controller(mock=True, mock_bin_positions=(0, 10, 20, 30, 40, 50)) as controller:
        with pytest.raises(CommandRejected, match="position_unknown"):
            controller.carousel_bin(0)
        controller.carousel_home(direction=-1, max_steps=1)
        for index in range(6):
            assert controller.carousel_bin(index)["cmd"] == "carousel.bin"
            assert controller.status()["carousel"]["position_steps"] == index * 10


def test_uncalibrated_mock_rejects_bin_selection():
    with Esp32Controller(mock=True) as controller:
        with pytest.raises(CommandRejected, match="bins_uncalibrated"):
            controller.carousel_bin(5)


def test_classifier_maps_predictions_without_actuation():
    np = pytest.importorskip("numpy")
    pytest.importorskip("tensorflow")
    from edge.vision.classifier import predict_image

    class Scores:
        def __init__(self, values):
            self.values = values

        def predict(self, _batch, verbose=0):
            return np.array([self.values])

    frame = np.zeros((16, 16, 3), dtype=np.uint8)
    for index in range(5):
        scores = [float(i == index) for i in range(5)]
        result = predict_image(Scores(scores), frame, image_size=(16, 16)).to_dict()
        assert result["bin_index"] == result["candidate_bin_index"] == index
        assert result["accepted"]
    fallback = predict_image(
        Scores([0.2] * 5), frame, image_size=(16, 16)
    ).to_dict()
    assert fallback["bin_index"] == 5
    assert fallback["candidate_bin_index"] == 0
    assert fallback["needs_review"]

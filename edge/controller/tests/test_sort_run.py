import pytest

from edge.controller.client import CommandRejected, Esp32Controller


def test_sort_waits_for_completed_event():
    with Esp32Controller(mock=True, mock_bin_positions=(0, 10, 20, 30, 40, 50)) as controller:
        with pytest.raises(CommandRejected, match='position_unknown'):
            controller.sort_run(5)
        controller.carousel_home(1, 10)
        result = controller.sort_run(5)
        assert result['cmd'] == 'sort.run'
        assert result['result'] == 'completed'
        assert result['position_steps'] == 50

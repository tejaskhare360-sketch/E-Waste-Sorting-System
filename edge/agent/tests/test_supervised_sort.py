from edge.controller import Esp32Controller
from .conftest import wait_for_prediction


def test_reviewed_sort_requires_review_and_waits_for_completion(local_client, agent_fixture):
    _, agent, _ = agent_fixture
    local_client.post('/api/camera/connect', json={'url': 'http://192.168.1.40:8080/video'})
    wait_for_prediction(local_client)
    controller = Esp32Controller(mock=True, mock_bin_positions=(0, 10, 20, 30, 40, 50))
    controller.start()
    agent.disconnect_controller()
    with agent._condition:
        agent._controller = controller
        agent._controller_mode = 'simulation'
    controller.carousel_home(1, 10)
    controller.set_mock_sensor('ir2', True)
    try:
        assert local_client.post('/api/sort', json={'category': 'Wires'}).status_code == 422
        response = local_client.post('/api/sort', json={'category': 'Wires', 'manual_reviewed': True})
        assert response.status_code == 200
        assert response.json()['operation']['result'] == 'completed'
        assert local_client.post('/api/sort', json={'category': 'Wires', 'manual_reviewed': True}).status_code == 422
    finally:
        agent.disconnect_controller()


def test_firmware_rejection_is_visible_and_does_not_latch_review(local_client, agent_fixture):
    _, agent, _ = agent_fixture
    local_client.post('/api/camera/connect', json={'url': 'http://192.168.1.40:8080/video'})
    wait_for_prediction(local_client)
    controller = Esp32Controller(mock=True)
    controller.start()
    agent.disconnect_controller()
    with agent._condition:
        agent._controller = controller
        agent._controller_mode = 'simulation'
    controller.carousel_home(1, 10)
    controller.set_mock_sensor('ir2', True)
    try:
        for _ in range(2):
            response = local_client.post('/api/sort', json={'category': 'Wires', 'manual_reviewed': True})
            assert response.status_code == 422
            assert 'bins_uncalibrated' in response.json()['detail']
    finally:
        agent.disconnect_controller()

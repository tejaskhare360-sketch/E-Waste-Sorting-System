import pytest

from edge.controller.client import CommandTimeout, ControllerError, Esp32Controller


def test_wait_matches_id_and_command_and_preserves_events():
    with Esp32Controller(mock=True, mock_bin_positions=(0, 10, 20, 30, 40, 50)) as c:
        c.carousel_home(1, 10)
        original = c._mock_transport.send
        def send(payload):
            event = dict(type='event', event='operation', result='completed', position_known=True)
            c._dispatch(dict(event, id=payload['id'] + 1, cmd='carousel.bin'))
            c._dispatch(dict(event, id=payload['id'], cmd='carousel.home'))
            original(payload)  # completion can arrive before the acknowledgement is read
        c._mock_transport.send = send
        result = c.carousel_bin_and_wait(2, timeout=0.1)
        assert result['cmd'] == 'carousel.bin' and result['position_steps'] == 20
        assert c.get_event(timeout=0.1) is not None


def test_ack_alone_does_not_complete():
    with Esp32Controller(mock=True) as c:
        c._mock_transport.send = lambda p: c._dispatch(dict(type='ack', id=p['id'], cmd=p['cmd']))
        with pytest.raises(CommandTimeout, match='completion'):
            c.carousel_bin(0, timeout=0.02)


def test_aborted_operation_does_not_advance():
    with Esp32Controller(mock=True) as c:
        def send(p):
            c._dispatch(dict(type='ack', id=p['id'], cmd=p['cmd']))
            c._dispatch(dict(type='event', event='operation', id=p['id'], cmd=p['cmd'], result='aborted', position_known=False))
        c._mock_transport.send = send
        with pytest.raises(ControllerError, match='did not complete'):
            c.carousel_bin_and_wait(0, timeout=0.1)

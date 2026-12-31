"""Wire messages reject state injection, unsafe shapes and invalid sequences."""

import json

import pytest

from shared.messages import parse_message


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "PLAYER_ACTION", "seq": 1, "action": "PUNCH", "server_time_ms": 1, "hp": 0},
        {"type": "PLAYER_ACTION", "seq": True, "action": "PUNCH", "server_time_ms": 1},
        {"type": "PLAYER_ACTION", "seq": 1.5, "action": "PUNCH", "server_time_ms": 1},
        {"type": "PLAYER_ACTION", "seq": 1, "action": "ADMIN_WIN", "server_time_ms": 1},
        {"type": "GAME_STATE", "winner": 0},
        {"type": "CREATE_ROOM", "name": "\n"},
        {"type": "JOIN_ROOM", "room_id": "../any", "name": "Player"},
    ],
)
def test_rejects_invalid_messages(payload):
    with pytest.raises(ValueError):
        parse_message(json.dumps(payload))


def test_message_size_and_valid_action():
    with pytest.raises(ValueError):
        parse_message("x" * 4097)
    message = parse_message(
        '{"type":"PLAYER_ACTION","seq":1,"action":"BLOCK","move":-1,"server_time_ms":1}'
    )
    assert message.move == -1

"""Combat correctness independent of rendering, webcam and server transport."""

from dataclasses import replace

from shared.actions import Action
from shared.combat import CombatEngine, CombatRules
from shared.models import MatchStatus


def match(rules=None):
    engine = CombatEngine(rules)
    engine.start()
    return engine


def test_punch_hits_once_at_impact_and_recovery_rejects_repeat():
    engine = match()
    assert engine.submit(0, Action.PUNCH)[0]
    assert not engine.submit(0, Action.PUNCH)[0]
    engine.advance(100)
    assert engine.state.fighters[1].hp == 100
    engine.advance(40)
    assert engine.state.fighters[1].hp == 90
    engine.advance(300)
    assert engine.state.fighters[1].hp == 90
    assert not engine.submit(0, Action.PUNCH)[0]


def test_block_reduces_damage_and_expires_without_input_refresh():
    engine = match()
    engine.submit(1, Action.BLOCK)
    engine.submit(0, Action.PUNCH)
    engine.advance(150)
    assert engine.state.fighters[1].hp == 97
    engine.advance(400)
    assert engine.state.fighters[1].action == Action.IDLE


def test_range_is_checked_at_impact_and_dodge_is_invulnerable():
    engine = match()
    engine.state.fighters[1].x = 1150
    engine.submit(0, Action.SPECIAL)
    engine.advance(450)
    assert engine.state.fighters[1].hp == 100
    engine = match()
    engine.submit(0, Action.PUNCH)
    engine.submit(1, Action.DODGE)
    engine.advance(150)
    assert engine.state.fighters[1].hp == 100


def test_special_consumes_energy_and_rejects_insufficient_energy():
    engine = match(replace(CombatRules(), energy_regen=0))
    assert engine.submit(0, Action.SPECIAL)[0]
    assert engine.state.fighters[0].energy == 0
    engine.advance(3000)
    assert not engine.submit(0, Action.SPECIAL)[0]
    assert engine.state.fighters[1].hp == 70


def test_simultaneous_knockouts_are_a_draw_and_restart_resets_combat():
    engine = match(replace(CombatRules(), max_hp=10))
    engine.submit(0, Action.PUNCH)
    engine.submit(1, Action.PUNCH)
    engine.advance(150)
    assert engine.state.status == MatchStatus.ENDED
    assert engine.state.winner is None
    assert [fighter.hp for fighter in engine.state.fighters] == [0, 0]
    old_tick = engine.state.tick
    engine.restart()
    assert engine.state.round_number == 2
    assert engine.state.tick == old_tick
    assert all(fighter.hp == 10 for fighter in engine.state.fighters)
    assert engine.submit(0, Action.PUNCH)[0]


def test_round_timer_and_input_lease_and_bounds():
    engine = match(replace(CombatRules(), round_seconds=1))
    engine.submit(0, Action.IDLE, move=-1)
    engine.advance(500)
    x = engine.state.fighters[0].x
    engine.advance(250)
    assert engine.state.fighters[0].x == x
    engine.advance(300)
    assert engine.state.status == MatchStatus.ENDED
    assert engine.state.reason == "Time limit"


def test_pause_freezes_simulation_and_clears_pending_attacks():
    engine = match()
    engine.submit(0, Action.PUNCH)
    engine.pause()
    engine.advance(2000)
    assert engine.state.time_ms == 0
    engine.state.status = MatchStatus.ACTIVE
    engine.advance(300)
    assert engine.state.fighters[1].hp == 100

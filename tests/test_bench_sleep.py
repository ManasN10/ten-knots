from bench.run import slept


def test_run_the_machine_slept_through_is_caught():
    # 300 s of work; the wall clock also counts a 20-minute sleep that the steady clock skips
    assert slept(0.0, 0.0, 1500.0, 300.0)


def test_awake_run_passes():
    assert not slept(0.0, 0.0, 300.4, 300.0)

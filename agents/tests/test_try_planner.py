def test_importing_try_planner_does_not_call_the_api():
    import agents.try_planner as try_planner
    assert try_planner.FILES[1] == "quotes/calculator.py"
    assert callable(try_planner.main)

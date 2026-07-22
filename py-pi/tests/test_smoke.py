"""Smoke test to verify pytest can run."""


def test_import_can_work():
    """Test that all modules can be imported."""
    import llm
    import agent
    import tools
    import cli
    import tests

    assert llm.__doc__ is not None
    assert agent.__doc__ is not None
    assert tools.__doc__ is not None
    assert cli.__doc__ is not None
    assert tests.__doc__ is not None

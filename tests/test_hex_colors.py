"""Focused test: malformed hex colors must be a clean error, not a traceback."""
from click.testing import CliRunner

from wallgen import cli


def test_short_hex_color_is_a_clean_error():
    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(
            cli,
            ["poly", "50", "-p", "3", "-sc", "1", "--only-color",
             "-c", "#ff", "-c", "#00ff00"],
        )
    assert result.exit_code == 1
    assert "Invalid color hex" in result.output
    assert "Traceback" not in result.output


def test_bad_hex_digits_are_a_clean_error():
    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(
            cli,
            ["poly", "50", "-p", "3", "-sc", "1", "--only-color",
             "-c", "#zzzzzz", "-c", "#00ff00"],
        )
    assert result.exit_code == 1
    assert "Invalid color hex" in result.output


def test_short_hex_outline_is_a_clean_error():
    runner = CliRunner()
    with runner.isolated_filesystem():
        result = runner.invoke(
            cli,
            ["poly", "50", "-p", "3", "-sc", "1", "-o", "#ff"],
        )
    assert result.exit_code == 1
    assert "Invalid color hex" in result.output
    assert "Traceback" not in result.output

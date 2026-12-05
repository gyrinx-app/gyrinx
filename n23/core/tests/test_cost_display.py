"""Test cost display formatting."""

from n23.models import format_cost_display


class TestFormatCostDisplay:
    """Test the format_cost_display function."""

    def test_positive_cost_without_sign(self):
        """Test positive cost without sign."""
        assert format_cost_display(5) == "5¢"
        assert format_cost_display(100) == "100¢"

    def test_positive_cost_with_sign(self):
        """Test positive cost with sign."""
        assert format_cost_display(5, show_sign=True) == "+5¢"
        assert format_cost_display(100, show_sign=True) == "+100¢"

    def test_negative_cost_without_sign(self):
        """Test negative cost without sign."""
        assert format_cost_display(-5) == "-5¢"
        assert format_cost_display(-100) == "-100¢"

    def test_negative_cost_with_sign(self):
        """Test negative cost with sign - should not add extra + sign."""
        assert format_cost_display(-5, show_sign=True) == "-5¢"
        assert format_cost_display(-100, show_sign=True) == "-100¢"

    def test_zero_cost(self):
        """Test zero cost."""
        assert format_cost_display(0) == "0¢"
        assert format_cost_display(0, show_sign=True) == "+0¢"

    def test_string_input(self):
        """Test string input that can be converted to int."""
        assert format_cost_display("5") == "5¢"
        assert format_cost_display("5", show_sign=True) == "+5¢"
        assert format_cost_display("-5") == "-5¢"

    def test_non_numeric_string(self):
        """Test non-numeric string returns as-is."""
        assert format_cost_display("2D6X10") == "2D6X10"
        assert format_cost_display("not_a_number") == "not_a_number"

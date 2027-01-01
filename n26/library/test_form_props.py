"""Project authoring Django forms into the React field list."""

import pytest
from django import forms

from n26.library.form_props import form_props
from n26.library.forms import StagedForm, generate_form
from n26.library.specs import specs

pytestmark = pytest.mark.django_db


class TestFormProps:
    def test_a_generated_form_lists_visible_fields_and_extras(self, default_pack):
        form = generate_form(specs()["create_rule"])()
        props = form_props(form)
        names = [field["name"] for field in props["fields"]]
        extras = [field["name"] for field in props["extras"]]
        assert "name" in names
        assert extras == ["qualifier", "library_author_help"]
        assert props["errors"] == []

    def test_a_bound_invalid_form_keeps_values_and_errors(self, default_pack):
        form = generate_form(specs()["create_rule"])({"name": ""})
        assert not form.is_valid()
        props = form_props(form)
        name = next(field for field in props["fields"] if field["name"] == "name")
        assert name["errors"]
        assert name["value"] == ""

    def test_the_staged_switch_starts_on(self):
        props = form_props(StagedForm())
        staged = props["fields"][0]
        assert staged["name"] == "staged"
        assert staged["kind"] == "checkbox"
        assert staged["checked"] is True

    def test_select_choices_are_strings(self, default_pack):
        form = generate_form(specs()["create_weapon"])()
        props = form_props(form)
        category = next(
            field for field in props["fields"] if field["name"] == "category"
        )
        assert category["kind"] == "select"
        assert all(isinstance(choice["value"], str) for choice in category["choices"])


class TestPlainForm:
    def test_hidden_fields_are_listed_apart_from_visible_ones(self):
        class Sample(forms.Form):
            token = forms.CharField(widget=forms.HiddenInput, initial="abc")
            title = forms.CharField()

        props = form_props(Sample())
        assert props["hidden"] == [{"name": "token", "value": "abc"}]
        assert [field["name"] for field in props["fields"]] == ["title"]

"""n26/core must not define a ModelForm.

Player-data writes go through operation(). ModelForm.save() skips the ledger
entry, the event and the repin. The scanner is scripts/check_n26_modelform.py.
"""

from pathlib import Path

from scripts.check_n26_modelform import ROOT, findings_in, main, python_files

CORE = ROOT / "n26" / "core"


def test_n26_core_has_something_to_scan_and_no_modelform():
    files = python_files(CORE)
    assert len(files) > 50
    assert [item for path in files for item in findings_in(path)] == []


def test_main_passes_on_n26_core():
    assert main([]) == 0


def test_a_modelform_subclass_is_reported(tmp_path: Path):
    path = tmp_path / "broken.py"
    path.write_text(
        "from django import forms\n\nclass GangEdit(forms.ModelForm):\n    pass\n",
        encoding="utf-8",
    )

    found = findings_in(path)

    assert found == [f"{path}:3: class GangEdit subclasses ModelForm"]


def test_an_imported_alias_is_still_a_modelform(tmp_path: Path):
    path = tmp_path / "aliased.py"
    path.write_text(
        "from django.forms import ModelForm as MF\n\nclass GangEdit(MF):\n    pass\n",
        encoding="utf-8",
    )

    found = findings_in(path)

    assert found == [
        f"{path}:1: imports ModelForm as MF",
        f"{path}:3: class GangEdit subclasses ModelForm",
    ]


def test_a_modelform_import_is_reported_on_its_own(tmp_path: Path):
    path = tmp_path / "imported.py"
    path.write_text("from django.forms import ModelForm\n", encoding="utf-8")

    assert findings_in(path) == [f"{path}:1: imports ModelForm as ModelForm"]


def test_an_assignment_inside_an_if_reaches_a_later_class(tmp_path: Path):
    path = tmp_path / "conditional.py"
    path.write_text(
        "from django import forms\n"
        "if True:\n"
        "    Base = forms.ModelForm\n"
        "class GangEdit(Base):\n"
        "    pass\n",
        encoding="utf-8",
    )

    assert findings_in(path) == [f"{path}:4: class GangEdit subclasses ModelForm"]


def test_a_function_local_alias_stays_in_the_function(tmp_path: Path):
    path = tmp_path / "local.py"
    path.write_text(
        "import django.forms as forms\n"
        "def hide():\n"
        "    Base = forms.ModelForm\n"
        "class GangEdit(Base):\n"
        "    pass\n",
        encoding="utf-8",
    )

    assert findings_in(path) == []


def test_an_assignment_alias_subclasses_modelform(tmp_path: Path):
    path = tmp_path / "assigned.py"
    path.write_text(
        "import django.forms as forms\n\n"
        "Base = forms.ModelForm\n\n"
        "class GangEdit(Base):\n"
        "    pass\n",
        encoding="utf-8",
    )

    assert findings_in(path) == [f"{path}:5: class GangEdit subclasses ModelForm"]


def test_a_plain_form_is_allowed(tmp_path: Path):
    path = tmp_path / "plain.py"
    path.write_text(
        "from django import forms\n\nclass GangEdit(forms.Form):\n    pass\n",
        encoding="utf-8",
    )

    assert findings_in(path) == []


def test_modelformset_factory_is_reported(tmp_path: Path):
    path = tmp_path / "formset.py"
    path.write_text(
        "from django.forms import modelformset_factory as build\n\nbuild(object)\n",
        encoding="utf-8",
    )

    assert findings_in(path) == [f"{path}:3: modelformset_factory builds a ModelForm"]


def test_modelform_factory_is_reported(tmp_path: Path):
    path = tmp_path / "factory.py"
    path.write_text(
        "from django.forms import modelform_factory\n\n"
        "GangEdit = modelform_factory(object, fields='__all__')\n",
        encoding="utf-8",
    )

    found = findings_in(path)

    assert found == [f"{path}:3: modelform_factory builds a ModelForm"]


def test_main_fails_on_a_broken_file(tmp_path: Path, capsys):
    path = tmp_path / "broken.py"
    path.write_text(
        "from django import forms\n\nclass GangEdit(forms.ModelForm):\n    pass\n",
        encoding="utf-8",
    )

    assert main([str(path)]) == 1
    assert "class GangEdit subclasses ModelForm" in capsys.readouterr().out


def test_library_admin_modelforms_are_outside_the_default_scan():
    """The scanner sees real ModelForms; n26/core is the boundary, not a blind pass."""
    found = findings_in(ROOT / "n26" / "library" / "admin.py")

    assert any("class GangTypeForm subclasses ModelForm" in line for line in found)
    assert any(
        "class InterstitialSlotForm subclasses ModelForm" in line for line in found
    )
    assert main([]) == 0

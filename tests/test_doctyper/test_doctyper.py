import re
import typing
from collections.abc import Callable, Sequence
from enum import Enum
from typing import TYPE_CHECKING, Any

import pytest
import typer
import typing_extensions
from typer._typing import Annotated, Literal
from typer.testing import CliRunner

if TYPE_CHECKING:
    from typing import Literal

runner = CliRunner()


def assert_run(
    args: Sequence[str],
    code: int,
    expected: str,
    func: Callable[..., None],
    regex: bool = True,
    stderr: bool = False,
) -> str:
    app = typer.DocTyper()
    app.command()(func)
    result = runner.invoke(app, args)
    output = result.output
    print(output)
    assert result.exit_code == code
    if regex:
        assert re.search(expected, output)
    else:
        assert expected in output
    return output


def assert_help(expected: str, func: Callable[..., None]) -> str:
    return assert_run(["--help"], 0, expected, func)


def test_doc_typer():
    app = typer.DocTyper()

    assert isinstance(app, typer.Typer)
    assert not app.pretty_exceptions_enable
    assert app._add_completion == "hidden"
    assert app.doctyper_opts.parse_docstrings
    assert app.doctyper_opts.show_none_defaults


def test_add_completion_hidden():
    def main(opt: str = "val"):
        """Main func."""

    output = assert_help(r"--opt\s+<str>\s+\[default: val\]", main)
    assert "--install-completion" not in output
    assert "--show-completion" not in output


def test_add_completion_override():
    app_false = typer.DocTyper(add_completion=False)
    assert not app_false._add_completion

    app_true = typer.DocTyper(add_completion=True)
    assert app_true._add_completion is True

    @app_true.command()
    def main():
        """Main func."""

    res = runner.invoke(app_true, ["--help"])
    assert res.exit_code == 0
    assert "--install-completion" in res.output
    assert "--show-completion" in res.output


def test_typer_add_completion_hidden():
    app = typer.Typer(add_completion="hidden")
    assert app._add_completion == "hidden"

    @app.command()
    def main(): ...

    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "--install-completion" not in res.output
    assert "--show-completion" not in res.output


def test_mutex_option():
    def main(
        foo: Annotated[str | None, typer.Option(mutex="group1")] = None,
        bar: Annotated[str | None, typer.Option(mutex="group1")] = None,
    ):
        """Test mutex options."""

    assert_run(["--foo", "val1"], 0, "", main)
    out = assert_run(
        ["--foo", "val1", "--bar", "val2"],
        2,
        r"Mutually exclusive options from 'group1' option group",
        main,
    )
    assert "--foo" in out
    assert "--bar" in out


def test_mutex_required():
    group1 = typer.Mutex("group1", required=True)

    def main(
        foo: Annotated[str | None, typer.Option(mutex=group1)] = None,
        bar: Annotated[str | None, typer.Option(mutex=group1)] = None,
    ):
        """Test required mutex options."""

    assert_run(["--foo", "val1"], 0, "", main)
    assert_run(["--bar", "val2"], 0, "", main)
    out = assert_run(
        [],
        2,
        r"Missing one of the required mutually exclusive options from 'group1'",
        main,
    )
    assert "--foo" in out
    assert "--bar" in out
    assert_run(
        ["--foo", "val1", "--bar", "val2"],
        2,
        r"Mutually exclusive options from 'group1' option group",
        main,
    )


@pytest.mark.parametrize("rich_markup_mode", ["rich", None])
@pytest.mark.parametrize(
    ("mutex", "marker"),
    [
        ("group1", "mutually exclusive: group1"),
        (typer.Mutex("group1"), "mutually exclusive: group1"),
        (typer.Mutex("group1", required=True), "exactly one of: group1"),
    ],
)
def test_mutex_option_help(
    rich_markup_mode: Literal["rich"] | None, mutex: str | typer.Mutex, marker: str
):
    app = typer.DocTyper(rich_markup_mode=rich_markup_mode)

    @app.command()
    def main(
        foo: Annotated[str | None, typer.Option(mutex=mutex)] = None,
        bar: str | None = None,
    ):
        """Test mutex options."""

    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert re.search(rf"--foo .*\[{marker}\]", res.output)
    assert not re.search(r"--bar .*(mutually exclusive|exactly one of)", res.output)


def test_mutex_option_no_default():
    def main(
        foo: Annotated[str, typer.Option(mutex="group1")],
        bar: Annotated[str | None, typer.Option(mutex="group1")] = None,
    ):
        """Test mutex options."""

    app = typer.DocTyper()
    app.command()(main)
    with pytest.raises(
        TypeError,
        match=r"Option 'foo' of option group 'group1' must not be required: .*"
        r"typer\.Mutex\('group1', required=True\)",
    ):
        typer.main.get_command(app)


def test_mutex_conflicting_declarations():
    def main(
        foo: Annotated[str | None, typer.Option(mutex="group1")] = None,
        bar: Annotated[
            str | None, typer.Option(mutex=typer.Mutex("group1", required=True))
        ] = None,
    ):
        """Test mutex options."""

    app = typer.DocTyper()
    app.command()(main)
    with pytest.raises(
        TypeError, match="Conflicting declarations for mutex group 'group1'"
    ):
        typer.main.get_command(app)


def test_option_group():
    from typer._click_option_group import GroupedOption, OptionGroup
    from typer._coercion import resolve_type_descriptor
    from typer.models import OptionInfo

    group = OptionGroup("group1")
    option = GroupedOption(
        ["--foo"],
        group=group,
        type_descriptor=resolve_type_descriptor(str, OptionInfo()),
    )
    assert option.group is group
    assert group.get_options() == {"foo": option}
    assert group.get_help_extra() == "option group: group1"


def test_show_none_defaults():
    def main(opt: str | None = None) -> None:
        """No docstring."""

    app = typer.DocTyper()
    app.command()(main)

    assert_help(r"opt\s+<str>\s+\[default: None\]", main)


def test_doc_argument():
    def main(arg: str):
        """Docstring.

        Args:
            arg: String Argument.
        """

    assert_help(r"arg\s+<str>\s+String Argument\. \[required\]", main)


def test_doc_option():
    def main(opt: str = "default"):
        """Docstring.

        Args:
            opt: String Option with Default.
        """

    assert_help(
        r"--opt\s+<str>\s+String Option with Default\. \[default: default\]", main
    )


def test_doc_flag():
    def main(flag: bool = True):
        """Docstring.

        Args:
            flag: Boolean Flag with Default.
        """

    assert_help(
        r"--flag\s+--no-flag\s+<bool>\s+Boolean Flag with Default\. \[default: flag\]",
        main,
    )


def test_choices_help():
    def main(choice: Literal["a", "b"]): ...

    assert_help(r"choice\s+<a\|b>\s+\[required\]", main)


def test_choices_valid_value():
    def main(choice: Literal["a", "b"]):
        print(f"The choice was {choice!r}")

    assert_run(["b"], 0, "The choice was 'b'", main, regex=False)


def test_choices_other_type():
    def main(choice: Literal[1, 2]):
        print(f"The choice was {choice!r}")

    assert_run(["2"], 0, "The choice was 2", main, regex=False)


def test_choices_invalid_value():
    app = typer.DocTyper()

    @app.command()
    def main(choice: Literal["a", "b"]): ...

    assert_run(
        ["c"],
        2,
        "Invalid value for 'choice': Value error, 'c' is not one of 'a', 'b'.",
        main,
        regex=False,
        stderr=True,
    )


def test_doc_non_google_style():
    def main(arg: str):
        """Docstring.

        :param arg: String Argument.
        """

    with pytest.raises(ValueError, match="Docstring style must be Google"):
        assert_help("", main)


def test_doc_long_description():
    def main(arg: str):
        """Short description.

        Longer description that spans more detail.

        Args:
            arg: String Argument.
        """

    assert_help(
        r"Short description\.\s+Longer description that spans more detail\.", main
    )


def test_choices_help_list():
    def main(choice: list[Literal["a", "b"]]): ...

    assert_help(
        r"(?s)\{choice\}\.\.\..*choice\.\.\.\s+<list\[a\|b\]>\s+\[required\]", main
    )


def test_choices_help_tuple():
    def main(choice: tuple[Literal["a", "b"], int]): ...

    assert_help(r"(?s)\{choice\}\.\.\..*choice\.\.\.\s+<a\|b,int>\s+\[required\]", main)


def test_choices_union():
    def main(choice: 'Literal["a"] | Literal["b"]'): ...

    assert_help(r"choice\s+<a\|b>\s+\[required\]", main)


def test_choices_union_list():
    def main(choice: 'list[Literal["a", "b"] | Literal["c", "d"]]'): ...

    assert_help(r"(?s)\{choice\}\.\.\..*choice\.\.\.\s+<list\[a\|b\|c\|d\]>", main)


def test_choices_union_error():
    def main(choice: 'Literal["a"] | str'): ...

    with pytest.raises(
        AssertionError, match="Typer currently doesn't support Union types"
    ):
        assert_help("", main)


def test_choices_non_unique():
    def main(choice: Literal["1", 1]): ...

    with pytest.raises(ValueError, match="Literal values must be unique"):
        assert_help("", main)

    class OneEnum(Enum):
        ONE_STR = "1"
        ONE_INT = 1

    def main(choice: OneEnum): ...

    with pytest.raises(ValueError, match="Enum values must be unique"):
        assert_help("", main)


def test_choices_non_unique_case_dependent():
    def case_sensitive(choice: Literal["a", "A"]): ...

    assert_help(r"choice\s+<a\|A>", case_sensitive)

    def case_insensitive(
        choice: Annotated[Literal["a", "A"], typer.Option(case_sensitive=False)],
    ): ...

    with pytest.raises(ValueError, match="Literal values must be unique"):
        assert_help("", case_insensitive)

    class CaseEnum(Enum):
        A = "a"
        B = "A"

    def enum_case_sensitive(choice: CaseEnum): ...

    assert_help(r"choice\s+<a\|A>", enum_case_sensitive)

    def enum_case_insensitive(
        choice: Annotated[CaseEnum, typer.Option(case_sensitive=False)],
    ): ...

    with pytest.raises(ValueError, match="Enum values must be unique"):
        assert_help("", enum_case_insensitive)


def test_future_annotations():
    def main(
        opt: "str | None" = None,  # future annotation would convert str | None to "str | None"
    ): ...

    assert_help(r"--opt\s+<str>\s+\[default: None\]", main)


def test_future_annotations_with_docstring():
    def main(
        opt: "str | None" = None,  # future annotation would convert str | None to "str | None"
    ):
        """Docstring.

        Args:
            opt: String Option with Default.
        """

    assert_help(r"--opt\s+<str>\s+String Option with Default\. \[default: None\]", main)


def test_help_preference():
    def main(
        doc_opt: Annotated[str, typer.Option()] = "string",
        ann_opt: Annotated[
            str, typer.Option(help="String Option with Annotated Help.")
        ] = "string",
    ):  # future annotation would convert str | None to "str | None"
        """Docstring.

        Args:
            doc_opt: String Option with Docstring Help.
            ann_opt: Not shown in help.
        """

    assert_help(
        r"--doc-opt\s+<str>\s+String Option with Docstring Help\. \[default: string\]",
        main,
    )
    assert_help(
        r"--ann-opt\s+<str>\s+String Option with Annotated Help\. \[default: string\]",
        main,
    )


def test_custom_annotated():
    def main(
        opt: Annotated["str | None", typer.Option(show_default="Custom")] = None,
    ):  # future annotation would convert str | None to "str | None"
        """Docstring.

        Args:
            opt: String Option with Custom Default.
        """

    assert_help(
        r"--opt\s+<str>\s+String Option with Custom Default\. \[default: \(Custom\)\]",
        main,
    )


@pytest.mark.parametrize(
    "type_",
    [
        pytest.param(
            typing_extensions.TypeAliasType, id="typing_extensions.TypeAliasType"
        ),
        pytest.param(
            getattr(typing, "TypeAliasType", None),
            marks=pytest.mark.skipif(
                not hasattr(typing, "TypeAliasType"),
                reason="TypeAliasType is not available",
            ),
            id="typing.TypeAliasType",
        ),
    ],
)
def test_typing_type_alias(type_: type[Any]):
    Alias = type_("Alias", Literal["a", "b"])

    def main(arg: Alias): ...

    assert_help(r"arg\s+<a\|b>\s+\[required\]", main)


def test_typing_annotated():
    def main(
        ann_arg: Annotated[str, typer.Argument(help="Annotated Argument.")],
    ): ...

    assert_help(
        r"ann_arg\s+<str>\s+Annotated Argument\. \[required\]",
        main,
    )


def test_typing_literal():
    def main(choice: Literal["a", "b"]): ...

    assert_help(r"choice\s+<a\|b>\s+\[required\]", main)


def test_ignore():
    def main(
        visible: str, invisible: Annotated[dict[str, str] | None, typer.Ignore()] = None
    ): ...

    assert_run(["vis", "--invisible", "123"], 2, "No such option: --invisible", main)


def test_test_ignore_doc():
    def main(
        visible: str, invisible: Annotated[dict[str, str] | None, typer.Ignore()] = None
    ):
        """Main function.

        Args:
            visible: This argument is visible.
            invisible: This argument isn't.
        """

    output = assert_help(
        r"visible\s+<str>\s+This argument is visible\.\s+\[required\]", main
    )
    assert "invisible" not in output


def test_ignore_no_default() -> None:
    def main(invisible: Annotated[dict[str, str] | None, typer.Ignore()]): ...

    with pytest.raises(
        ValueError, match="Default missing for ignored argument: invisible"
    ):
        assert_help("", main)

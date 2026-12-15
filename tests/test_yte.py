import builtins
import importlib
import json
from pathlib import Path
import sys
import tempfile
import yte
import yte.cli
import textwrap
import pytest
import yaml
import subprocess as sp
from yte.context import Context
from yte.document import Document, Subdocument

from yte.exceptions import YteError

import numpy as np


real_import = builtins.__import__


def monkey_no_numpy(name, globals=None, locals=None, fromlist=(), level=0):
    if name == "numpy":
        raise ModuleNotFoundError("Module numpy not found (mocked).")
    return real_import(
        name, globals=globals, locals=locals, fromlist=fromlist, level=level
    )


def _process(yaml_str, **kwargs):
    return yte.process_yaml(
        textwrap.dedent(yaml_str),
        **kwargs,
    )


def test_ifelse():
    result = _process(
        """
    ?if True:
      foo: 1
    ?elif False:
      bar: 2
    ?else:
      bar: 1
    """
    )
    assert result == {"foo": 1}


def test_for():
    result = _process(
        """
    ?for i in range(2):
        ?f"key{i}": 1
        ?if i == 1:
            foo: True
    """
    )
    assert result == {"key0": 1, "key1": 1, "foo": True}


def test_list():
    result = _process(
        """
        - foo
        - bar
        - ?if True:
            baz
          ?else:
            bar
        """
    )
    assert result == ["foo", "bar", "baz"]


def test_if_list():
    result = _process(
        """
        ?if True:
          - a
          - b
        """
    )
    assert result == ["a", "b"]


def test_fail_mixed_loop_return():
    with pytest.raises(YteError):
        _process(
            """
            ?for i in range(2):
              ?if i == 0:
                - foo
              ?else:
                bar: True
            """
        )


def test_unexpected_elif():
    with pytest.raises(YteError):
        _process(
            """
            ?elif True:
              foo: True
            """
        )


def test_unexpected_else():
    with pytest.raises(YteError):
        _process(
            """
            ?else:
              foo: True
            """
        )


def test_custom_import():
    result = _process(
        """
        __definitions__:
          - from itertools import product
        ?for a in product([1, 2], [3]):
          - a
        """
    )
    assert result == ["a"] * 2


def test_variable_definition1():
    result = _process(
        """
        __definitions__:
          - test = "foo"

        ?test:
          1
        """
    )
    assert result == {"foo": 1}


def test_variable_definition2():
    result = _process(
        """
        __definitions__:
          - foo = "bar"
          - test = "foo"

        ?f"{test}":
          1
        """
    )
    assert result == {"foo": 1}


def test_variable_definition3():
    result = _process(
        """
        __definitions__:
          - test = "foo"

        bar: ?test

        ?for item in ["foo", "baz"]:
            __definitions__:
              - and_now = "for something completely different"
            ?item: ?and_now
        """
    )
    assert result == {
        "bar": "foo",
        "foo": "for something completely different",
        "baz": "for something completely different",
    }


def test_custom_import_syntax_error():
    with pytest.raises(YteError):
        _process(
            """
          __definitions__:
            from itertools import product
          """
        )


def test_variable_definition():
    result = _process(
        """
        __definitions__:
          - foo = 1
        ?for a in range(2):
          - ?foo
        """
    )
    assert result == [1] * 2


def test_func_definition():
    result = _process(
        """
        __definitions__:
          - |
            def foo():
                return 1
        ?for a in range(2):
          - ?foo()
        """
    )
    assert result == [1] * 2


def test_cli():
    sp.check_call("echo -e '?if True:\n  foo: 1' | yte", shell=True)


def test_colon():
    result = _process(
        """
        ?for sample in ["normal", "tumor"]:
          '?f"{sample}: observations"': 1
        """
    )
    assert result == {"normal: observations": 1, "tumor: observations": 1}


def test_colon_unquoted():
    with pytest.raises(yaml.scanner.ScannerError):
        _process(
            """
            ?for sample in ["normal", "tumor"]:
              ?f"{sample}: observations": 1
            """
        )


def test_outfile():
    with tempfile.NamedTemporaryFile(mode="w") as tmp:
        _process(
            """
            foo
            """,
            outfile=tmp,
        )


def test_simple_error():
    with pytest.raises(YteError):
        _process(
            """
            ?unknown_var
            """
        )


def test_definitions_error():
    with pytest.raises(YteError):
        _process(
            """
            __definitions__:
              - blpasd sad
            """
        )


def test_conditional_error():
    with pytest.raises(YteError):
        _process(
            """
            ?if asdkn:
              "foo"
            """
        )


def test_variables():
    result = _process(
        """
        __variables__:
          foo: "x"
          bar: 3

        ?foo: 1
        bar: ?bar
        """
    )
    assert result == {"x": 1, "bar": 3}


def test_variables_error():
    with pytest.raises(YteError):
        _process(
            """
            __variables__:
              foo: ?some error
            """
        )


def test_disable_definitions():
    with pytest.raises(YteError):
        _process(
            """
            __definitions__:
              - foo = 1
            """,
            disable_features=["definitions"],
        )


def test_disable_variables():
    with pytest.raises(YteError):
        _process(
            """
            __variables__:
              foo: 1
            """,
            disable_features=["variables"],
        )


def test_disable_invalid_feature():
    with pytest.raises(ValueError):
        _process(
            """
            __variables__:
              foo: 1
            """,
            disable_features=["bar"],
        )


def test_invalid_variables():
    with pytest.raises(YteError):
        _process(
            """
            __variables__:
              - foo: 1
            """,
        )


def test_doc_object():
    result = _process(
        """
        foo: 1
        other:
          some: 2
          bar: ?this["foo"] + this["other"]["some"]
        ?f"yetanother-{this['foo']}": 2
        other-items: ?sorted(this["other"].items())
        """
    )

    assert result == {
        "foo": 1,
        "other": {"some": 2, "bar": 3},
        "yetanother-1": 2,
        "other-items": [("bar", 3), ("some", 2)],
    }


@pytest.fixture
def dummy_document():
    doc = Document()
    doc.inner.inner["foo"] = "bar"
    return doc


@pytest.fixture
def dummy_document_complex():
    doc = Document()
    doc.inner.inner["foo"] = Subdocument()
    doc.inner.inner["foo"].inner = {"bar": 1}
    return doc


def test_doc_items(dummy_document):
    assert list(dummy_document.items()) == [("foo", "bar")]


def test_doc_keys(dummy_document):
    assert list(dummy_document.keys()) == ["foo"]


def test_doc_len(dummy_document):
    assert len(dummy_document) == 1


def test_doc_repr(dummy_document):
    assert repr(dummy_document) == "{'foo': 'bar'}"


def test_doc_insert():
    dummy_document = Document()
    context = Context()
    context.rendered += ["foo", "bar"]
    dummy_document._insert(context, 1)
    assert dummy_document == {"foo": {"bar": 1}}


def test_doc_eq(dummy_document):
    assert dummy_document == dummy_document
    assert dummy_document == {"foo": "bar"}
    assert dummy_document != 1


def test_doc_dpath_get(dummy_document_complex):
    assert dummy_document_complex.dpath_get("foo/bar") == 1


def test_doc_dpath_search(dummy_document_complex):
    assert dummy_document_complex.dpath_search("foo/bar") == {"foo": {"bar": 1}}


def test_doc_dpath_fallback(dummy_document_complex):
    assert dummy_document_complex["foo/bar"] == 1


def test_doc_dpath_fallback_key_error(dummy_document_complex):
    with pytest.raises(KeyError):
        dummy_document_complex["some"]


def test_require_use_yte():
    result = _process(
        """
    __use_yte__: true
    ?if True:
        foo: 1
    ?else:
        bar: 1
    """,
        require_use_yte=True,
    )
    assert result == {"foo": 1}


def test_require_use_yte_not_found():
    result = _process(
        """
    ?if True:
        foo: 1
    """,
        require_use_yte=True,
    )
    assert result == {"?if True": {"foo": 1}}


def test_require_use_yte_false():
    result = _process(
        """
    __use_yte__: false
    ?if True:
        foo: 1
    """,
        require_use_yte=True,
    )
    assert result == {"?if True": {"foo": 1}}


def test_complex_1():
    _process(
        """
    __use_yte__: true
    html:
        head:
            title: Test landing page
        body:
            div:
                class: foo
                content:
                    - p: Hello, this is some text. How do we get a tag into it? We could avoid tags and just render this as markdown.
                    - p:
                        class: bar
                        content:
                            - This is untagged text
                            - span:
                                content: This is a span
                                class: bold
                            - This is more untagged text
                    - ?if True:
                        markdown: |
                            # This is a markdown heading
                            This is some markdown text
                      ?else:
                        markdown: |
                            # This is a different markdown heading
                            This is some different markdown text
    """  # noqa: B950
    )


def test_numpy():
    result = _process(
        """
    __use_yte__: true
    foo:
        bar:
            ?for val in someval:
                ?val: 1
    """,
        variables={"someval": np.array(["a", "b", "c"])},
    )
    assert result == {"foo": {"bar": {"a": 1, "b": 1, "c": 1}}}


def test_empty_dict():
    result = _process(
        """
    __use_yte__: true
    foo: {}
    """,
    )
    assert result == {"foo": {}}


def test_expr_dict():
    result = _process(
        """
    __use_yte__: true
    foo:
        bar:
            ?someval
    """,
        variables={"someval": {"a": 1, "b": 2}},
    )
    assert result == {"foo": {"bar": {"a": 1, "b": 2}}}


def test_numpy_list():
    result = _process(
        """
    __use_yte__: true
    foo:
        bar:
            ?list(someval)
    """,
        variables={"someval": np.array(["a", "b", "c"])},
    )
    print(result)
    assert result == {"foo": {"bar": ["a", "b", "c"]}}


def test_numpy_array():
    result = _process(
        """
    __use_yte__: true
    foo:
        bar:
            ?someval
    """,
        variables={"someval": np.array(["a", "b", "c"])},
    )
    print(result)
    assert result == {"foo": {"bar": ["a", "b", "c"]}}


def test_numpy_2d_array():
    result = _process(
        """
    __use_yte__: true
    foo:
        bar:
            ?someval
    """,
        variables={"someval": np.array([["a", "b", "c"]])},
    )
    assert result == {"foo": {"bar": [["a", "b", "c"]]}}


def test_numpy_missing(monkeypatch):
    # Simulate numpy being unavailable
    monkeypatch.setattr("builtins.__import__", monkey_no_numpy)
    # temporarily remove numpy from sys.modules if it exists
    orig_numpy = sys.modules.get("numpy")
    if "numpy" in sys.modules:
        del sys.modules["numpy"]
    importlib.reload(yte.value_handler)

    result = _process(
        """
    __use_yte__: true
    foo:
        bar:
            ?someval
        baz:
            ?5
        buz:
            ?someotherval
    """,
        variables={"someval": ["a", "b", "c"], "someotherval": {"a": 1, "b": 2}},
    )
    assert result == {
        "foo": {"bar": ["a", "b", "c"], "baz": 5, "buz": {"a": 1, "b": 2}}
    }
    # restore numpy in sys.modules if it was originally present
    if orig_numpy is not None:
        sys.modules["numpy"] = orig_numpy
    importlib.reload(yte.value_handler)


def test_skip_in_list():
    result = _process(
        """
    foo:
        - ?SKIP
        - bar
        - ?if True:
            ?SKIP
          ?else:
            15
    """
    )
    assert result == {"foo": ["bar"]}


def test_skip_conditional_before_dict():
    result = _process(
        """
    foo:
        - ?if True:
            ?SKIP
        - foo2: bar
    """
    )
    assert result == {"foo": [{"foo2": "bar"}]}


def test_merge_nested_list_loop():
    result = _process(
        """
    foo:
        - bar
        - baz
        - <:
            ?for i in range(2):
                - ?i
    """
    )
    assert result == {"foo": ["bar", "baz", 0, 1]}


def test_merge_nested_list():
    result = _process(
        """
    foo:
        - bar
        - baz
        - <:
            - 1
            - 2
        - sub: 3
    """
    )
    assert result == {"foo": ["bar", "baz", 1, 2, {"sub": 3}]}


def test_merge_nested_list_multikey_fail():
    with pytest.raises(YteError):
        _process(
            """
        foo:
            - bar
            - baz
            - <:
                - 1
                - 2
              sub: 3
        """
        )


def test_merge_nested_list_no_list_type():
    with pytest.raises(YteError):
        _process(
            """
        foo:
            - bar
            - baz
            - <: 2
        """
        )


def test_merge_nested_dict():
    result = _process(
        """
    foo:
        bar: 1
        <:
            baz: 2
            qux: 3
    """
    )
    assert result == {"foo": {"bar": 1, "baz": 2, "qux": 3}}


def test_merge_nested_dict_toplevel():
    result = _process(
        """
    <:
        baz: 2
        qux: 3
    """
    )
    assert result == {"baz": 2, "qux": 3}


def test_merge_nested_dict_no_dict_fail():
    with pytest.raises(YteError):
        _process(
            """
        foo:
            bar: 1
            <: 2
        """
        )


def test_merge_nested_list_index_access():
    result = _process(
        """
        x:
            - a1
            - a2
            - a3
            - <:
                ?for i in range(4, 7):
                  - ?f"a{i}"
        y1: ?this["x"][1]
        y2: ?this["x"][4]
        y3: ?this["x"][5]
        """
    )
    assert result == {
        "x": ["a1", "a2", "a3", "a4", "a5", "a6"],
        "y1": "a2",
        "y2": "a5",
        "y3": "a6",
    }


def _cli(args):
    args = yte.cli.get_argument_parser().parse_args(args)
    yte.cli.Cli(args).handle_args()


def _test_cli(
    template,
    variables_for_file=None,
    variables_for_args=None,
    expected_output=None,
    variable_file_format="json",
):
    with tempfile.NamedTemporaryFile(mode="w") as tmp, tempfile.NamedTemporaryFile(
        mode="w", delete=False
    ) as tmp_out, tempfile.NamedTemporaryFile(
        mode="w", suffix=f".{variable_file_format}"
    ) as tmp_vars:
        tmp.write(textwrap.dedent(template))
        if variable_file_format == "json":
            json.dump(variables_for_file, tmp_vars)
        elif variable_file_format == "yaml":
            yaml.dump(variables_for_file, tmp_vars)
        # empty file in the else case

        tmp.flush()
        tmp_vars.flush()

        _cli(
            [
                "--template",
                tmp.name,
                "--output",
                tmp_out.name,
                "--variable-file",
                tmp_vars.name,
                "--variables",
            ]
            + [f"{key}={value}" for key, value in (variables_for_args or {}).items()]
        )

        tmp_out.close()

        with open(tmp_out.name, "r") as tmp_out:
            assert yaml.load(tmp_out, Loader=yaml.SafeLoader) == expected_output
        Path(tmp_out.name).unlink()


def test_cli_version():
    _cli(["--version"])


@pytest.mark.parametrize("variable_file_format", ["json", "yaml"])
def test_cli_success(variable_file_format):
    _test_cli(
        """
        foo: ?var1
        bar: ?var2
        baz: ?var3
        """,
        variables_for_file={"var1": 0, "var2": 2, "var3": 3},
        variables_for_args={"var1": 1, "var2": 2},
        expected_output={
            "foo": 1,
            "bar": 2,
            "baz": 3,
        },
        variable_file_format=variable_file_format,
    )


def test_cli_invalid_variable_file_format():
    with pytest.raises(ValueError):
        _test_cli(
            """
            foo: ?var1
            """,
            variables_for_file={"var1": 1.2},
            variable_file_format="txt",
        )


def test_cli_invalid_variables_file():
    with pytest.raises(ValueError):
        _test_cli(
            """
            foo: ?var1
            """,
            variables_for_file=[1.2, 3],
        )

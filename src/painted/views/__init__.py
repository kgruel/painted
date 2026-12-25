"""Views: view-layer primitives (data/state -> Block).

Public namespace for Painted view-layer APIs.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .pictures._default import draw as draw
    from .pictures._picture import Picture as Picture
    from .pictures.chart import Chart as Chart
    from .pictures.flame import Flame as Flame
    from .pictures.table import AUTO as AUTO
    from .pictures.table import Column as Column
    from .pictures.table import Fill as Fill
    from .pictures.table import Table as Table
    from .pictures.tree import Tree as Tree

__all__ = [
    # Aesthetic
    "Palette",
    "DEFAULT_PALETTE",
    "NORD_PALETTE",
    "MONO_PALETTE",
    "PAINTED_PALETTE",
    "current_palette",
    "use_palette",
    "reset_palette",
    "IconSet",
    "ASCII_ICONS",
    "current_icons",
    "use_icons",
    "reset_icons",
    # Borders
    "BorderChars",
    "ROUNDED",
    "HEAVY",
    "DOUBLE",
    "LIGHT",
    "ASCII",
    "current_borders",
    "use_borders",
    "reset_borders",
    # Theme
    "Theme",
    "DEFAULT_THEME",
    "NORD_THEME",
    "MONO_THEME",
    "PAINTED_THEME",
    "use_theme",
    "reset_theme",
    # Vocabularies
    "Role",
    "Vocabulary",
    "Thresholds",
    "use_vocabularies",
    "current_vocabularies",
    "reset_vocabularies",
    "mark_style",
    # Ref schemes — the denotation channel's sibling declaration
    "RefScheme",
    "use_refs",
    "current_ref_schemes",
    "reset_refs",
    "resolve_ref",
    # Pictures
    "Picture",
    "Table",
    "Column",
    "AUTO",
    "Fill",
    "EllipsisSide",
    "Tree",
    "NodeRenderer",
    "Chart",
    "Flame",
    "draw",
    # Stateless views
    "render_traceback",
    "sparkline",
    "sparkline_with_range",
    "cost_meter",
    # Host-rung scroll evidence (law-6) + frame assembly (0.13)
    "evidence_row",
    "assemble_frame",
    "callout",
    "Severity",
    "SpinnerState",
    "SpinnerFrames",
    "spinner",
    "DOTS",
    "LINE",
    "BRAILLE",
    "ProgressState",
    "progress_bar",
    "render_big",
    "BigTextFormat",
    "BIG_GLYPHS",
    # Stateful views
    "ListState",
    "list_view",
    "TextInputState",
    "text_input",
    "DataExplorerState",
    "DataNode",
    "data_explorer",
    "flatten",
    # Profile bridge
    "ProfileResult",
    "profile",
    "parse_collapsed",
    # Record rendering
    "PayloadLens",
    "GutterFn",
    "AttentionFn",
    "record_line",
    "record_timeline",
    "record_map",
    "record_line_composed",
    "apply_gutter",
    "apply_attention",
    "record_gutter",
    "gutter_lifecycle",
    "gutter_freshness",
    "gutter_pass_fail",
    "attention_staleness",
    "attention_novelty",
    "attention_blocked",
    "attention_relevance",
]

_LAZY_IMPORTS: dict[str, tuple[str, str]] = {
    # Aesthetic
    "Palette": ("..palette", "Palette"),
    "DEFAULT_PALETTE": ("..palette", "DEFAULT_PALETTE"),
    "NORD_PALETTE": ("..palette", "NORD_PALETTE"),
    "MONO_PALETTE": ("..palette", "MONO_PALETTE"),
    "PAINTED_PALETTE": ("..palette", "PAINTED_PALETTE"),
    "current_palette": ("..palette", "current_palette"),
    "use_palette": ("..palette", "use_palette"),
    "reset_palette": ("..palette", "reset_palette"),
    "IconSet": ("..icon_set", "IconSet"),
    "ASCII_ICONS": ("..icon_set", "ASCII_ICONS"),
    "current_icons": ("..icon_set", "current_icons"),
    "use_icons": ("..icon_set", "use_icons"),
    "reset_icons": ("..icon_set", "reset_icons"),
    # Borders
    "BorderChars": ("..core.borders", "BorderChars"),
    "ROUNDED": ("..core.borders", "ROUNDED"),
    "HEAVY": ("..core.borders", "HEAVY"),
    "DOUBLE": ("..core.borders", "DOUBLE"),
    "LIGHT": ("..core.borders", "LIGHT"),
    "ASCII": ("..core.borders", "ASCII"),
    "current_borders": ("..core.borders", "current_borders"),
    "use_borders": ("..core.borders", "use_borders"),
    "reset_borders": ("..core.borders", "reset_borders"),
    # Theme
    "Theme": ("..theme", "Theme"),
    "DEFAULT_THEME": ("..theme", "DEFAULT_THEME"),
    "NORD_THEME": ("..theme", "NORD_THEME"),
    "MONO_THEME": ("..theme", "MONO_THEME"),
    "PAINTED_THEME": ("..theme", "PAINTED_THEME"),
    "use_theme": ("..theme", "use_theme"),
    "reset_theme": ("..theme", "reset_theme"),
    # Vocabularies
    "Role": ("..vocabulary", "Role"),
    "Vocabulary": ("..vocabulary", "Vocabulary"),
    "Thresholds": ("..vocabulary", "Thresholds"),
    "use_vocabularies": ("..vocabulary", "use_vocabularies"),
    "current_vocabularies": ("..vocabulary", "current_vocabularies"),
    "reset_vocabularies": ("..vocabulary", "reset_vocabularies"),
    "mark_style": ("..vocabulary", "mark_style"),
    # Ref schemes
    "RefScheme": ("..refs", "RefScheme"),
    "use_refs": ("..refs", "use_refs"),
    "current_ref_schemes": ("..refs", "current_ref_schemes"),
    "reset_refs": ("..refs", "reset_refs"),
    "resolve_ref": ("..refs", "resolve_ref"),
    # Pictures
    "Picture": (".pictures._picture", "Picture"),
    "Table": (".pictures.table", "Table"),
    "Column": (".pictures.table", "Column"),
    "AUTO": (".pictures.table", "AUTO"),
    "Fill": (".pictures.table", "Fill"),
    "EllipsisSide": (".components._line_ellipsis", "EllipsisSide"),
    "Tree": (".pictures.tree", "Tree"),
    "NodeRenderer": (".pictures.tree", "NodeRenderer"),
    "Chart": (".pictures.chart", "Chart"),
    "Flame": (".pictures.flame", "Flame"),
    "draw": (".pictures._default", "draw"),
    # Stateless views
    "render_traceback": ("._traceback", "render_traceback"),
    "sparkline": (".components._sparkline", "sparkline"),
    "sparkline_with_range": (".components._sparkline", "sparkline_with_range"),
    "cost_meter": (".components._meter", "cost_meter"),
    "evidence_row": ("._frame", "evidence_row"),
    "assemble_frame": ("._frame", "assemble_frame"),
    "callout": (".components._callout", "callout"),
    "Severity": (".components._callout", "Severity"),
    "SpinnerState": (".components._spinner", "SpinnerState"),
    "SpinnerFrames": (".components._spinner", "SpinnerFrames"),
    "spinner": (".components._spinner", "spinner"),
    "DOTS": (".components._spinner", "DOTS"),
    "LINE": (".components._spinner", "LINE"),
    "BRAILLE": (".components._spinner", "BRAILLE"),
    "ProgressState": (".components.progress", "ProgressState"),
    "progress_bar": (".components.progress", "progress_bar"),
    "render_big": (".big_text", "render_big"),
    "BigTextFormat": (".big_text", "BigTextFormat"),
    "BIG_GLYPHS": (".big_text", "BIG_GLYPHS"),
    # Stateful views
    "ListState": (".components._list_view", "ListState"),
    "list_view": (".components._list_view", "list_view"),
    "TextInputState": (".components._text_input", "TextInputState"),
    "text_input": (".components._text_input", "text_input"),
    "DataExplorerState": (".components._data_explorer", "DataExplorerState"),
    "DataNode": (".components._data_explorer", "DataNode"),
    "data_explorer": (".components._data_explorer", "data_explorer"),
    "flatten": (".components._data_explorer", "flatten"),
    # Profile bridge
    "ProfileResult": ("._profile", "ProfileResult"),
    "profile": ("._profile", "profile"),
    "parse_collapsed": ("._profile", "parse_collapsed"),
    # Record rendering
    "PayloadLens": (".record", "PayloadLens"),
    "GutterFn": (".record", "GutterFn"),
    "AttentionFn": (".record", "AttentionFn"),
    "record_line": (".record", "record_line"),
    "record_timeline": (".record", "record_timeline"),
    "record_map": (".record", "record_map"),
    "record_line_composed": (".record", "record_line_composed"),
    "apply_gutter": (".record", "apply_gutter"),
    "apply_attention": (".record", "apply_attention"),
    "record_gutter": (".record", "record_gutter"),
    "gutter_lifecycle": (".record", "gutter_lifecycle"),
    "gutter_freshness": (".record", "gutter_freshness"),
    "gutter_pass_fail": (".record", "gutter_pass_fail"),
    "attention_staleness": (".record", "attention_staleness"),
    "attention_novelty": (".record", "attention_novelty"),
    "attention_blocked": (".record", "attention_blocked"),
    "attention_relevance": (".record", "attention_relevance"),
}


def __dir__() -> list[str]:
    return list(__all__) + list(globals())


def __getattr__(name: str):
    spec = _LAZY_IMPORTS.get(name)
    if spec is None:
        raise AttributeError(f"module 'painted.views' has no attribute {name!r}")

    module_path, attr = spec
    import importlib

    mod = importlib.import_module(module_path, __name__)
    value = getattr(mod, attr)
    globals()[name] = value
    return value

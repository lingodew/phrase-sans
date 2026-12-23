"""Preserve Inter's original GPOS kerning and mark anchors across all marked glyph variants."""

from __future__ import annotations

from copy import copy

from fontTools.ttLib.tables import otTables as ot


def _alias_coverage_and_rows(coverage, rows, aliases_by_base: dict[str, list[str]], order: dict[str, int]):
    """Expand a Coverage (and parallel rows list) to include all alias glyphs, sorted by GID."""
    if not coverage or not coverage.glyphs:
        return
    if rows is None:
        expanded = set(coverage.glyphs)
        for g in list(coverage.glyphs):
            if g in aliases_by_base:
                expanded.update(aliases_by_base[g])
        coverage.glyphs = sorted(expanded, key=lambda n: order[n])
    else:
        row_map = {g: row for g, row in zip(coverage.glyphs, rows)}
        for g in list(row_map):
            if g in aliases_by_base:
                for alias in aliases_by_base[g]:
                    row_map[alias] = row_map[g]
        sorted_glyphs = sorted(row_map, key=lambda n: order[n])
        coverage.glyphs = sorted_glyphs
        rows[:] = [row_map[g] for g in sorted_glyphs]


def restore_layout(font, original_gpos, aliases_by_base: dict[str, list[str]]) -> None:
    """Restore Inter's GPOS (kerning, cpsp, mark, mkmk) and GDEF classes for all alias glyphs.

    Guarantees that switching between plain, wavy, solid underline, and highlighter
    variants causes ZERO horizontal or vertical metric shift.
    """
    order = font.getReverseGlyphMap()

    # 1. Propagate GDEF glyph classes to all aliases
    if "GDEF" in font and getattr(font["GDEF"].table, "GlyphClassDef", None):
        gdef_classes = font["GDEF"].table.GlyphClassDef.classDefs
        for base, aliases in aliases_by_base.items():
            if base in gdef_classes:
                cls = gdef_classes[base]
                for alias in aliases:
                    gdef_classes[alias] = cls

    # 2. Propagate GPOS lookups directly in-place (preserving exact subtable precedence)
    gpos = original_gpos.table
    for lookup in gpos.LookupList.Lookup:
        for sub in lookup.SubTable:
            table = getattr(sub, "ExtSubTable", sub)

            # SinglePos (e.g. cpsp)
            if isinstance(table, ot.SinglePos):
                if table.Format == 1:
                    _alias_coverage_and_rows(table.Coverage, None, aliases_by_base, order)
                elif table.Format == 2:
                    _alias_coverage_and_rows(table.Coverage, table.Value, aliases_by_base, order)
                    table.ValueCount = len(table.Value)
                continue

            # MarkBasePos (accent attachments on base letters)
            if hasattr(table, "BaseCoverage"):
                _alias_coverage_and_rows(
                    table.BaseCoverage,
                    table.BaseArray.BaseRecord,
                    aliases_by_base,
                    order,
                )
                table.BaseArray.BaseCount = len(table.BaseArray.BaseRecord)
                continue

            # PairPos Format 1 (explicit glyph pairs — Inter has almost zero ASCII-ASCII fmt1 pairs,
            # so expanding aliases in-place adds only ~4k entries and preserves exact fmt1>fmt2 priority)
            if hasattr(table, "PairSet"):
                for pair_set in table.PairSet:
                    additions = []
                    for rec in pair_set.PairValueRecord:
                        if rec.SecondGlyph in aliases_by_base:
                            for alias in aliases_by_base[rec.SecondGlyph]:
                                dup = copy(rec)
                                dup.SecondGlyph = alias
                                additions.append(dup)
                    if additions:
                        pair_set.PairValueRecord.extend(additions)
                        pair_set.PairValueRecord.sort(key=lambda r: order[r.SecondGlyph])
                        pair_set.PairValueCount = len(pair_set.PairValueRecord)
                _alias_coverage_and_rows(table.Coverage, table.PairSet, aliases_by_base, order)
                table.PairSetCount = len(table.PairSet)
                continue

            # PairPos Format 2 (class-based kerning — 99% of Inter kerning; zero matrix growth!)
            if hasattr(table, "ClassDef1"):
                _alias_coverage_and_rows(table.Coverage, None, aliases_by_base, order)
                for cdef in (table.ClassDef1.classDefs, table.ClassDef2.classDefs):
                    additions = {}
                    for base, aliases in aliases_by_base.items():
                        if base in cdef:
                            cls = cdef[base]
                            for alias in aliases:
                                additions[alias] = cls
                    cdef.update(additions)

    font["GPOS"] = original_gpos

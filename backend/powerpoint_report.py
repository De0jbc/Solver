"""Editable executive PowerPoint reports built only from supplied solver evidence.

No optimizer, provider client or network access is used here. Native PowerPoint
text, tables, charts and speaker notes remain editable after download.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from math import isfinite
from zoneinfo import ZoneInfo
import base64
import json
import re

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

MIME_TYPE = 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
WIDTH, HEIGHT = 13.333333, 7.5
NAVY, TEAL, INK = '10283F', '008C82', '1C344A'
MUTED, LIGHT, WHITE = '61758A', 'F1F5F8', 'FFFFFF'
BORDER, GREEN, AMBER = 'DCE5EC', '087C68', 'B36A19'
FONT = 'Aptos'
METRICS = [('Fill rate', 'fill_rate_pct', '%'), ('Shortage', 'shortage_cases', 'cases'),
           ('Physical cost', 'physical_cost_eur', 'EUR'), ('Freight cost', 'freight_cost_eur', 'EUR')]


def _rgb(value):
    return RGBColor.from_string(value)


def _safe(value):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(value))


def _clip(value, limit):
    text = re.sub(r'\s+', ' ', _safe(value)).strip()
    if len(text) <= limit:
        return text
    shortened = text[:max(1, limit - 1)]
    boundary = shortened.rfind(' ')
    if boundary >= len(shortened) - 24:
        shortened = shortened[:boundary]
    return shortened.rstrip(' ,;:') + '\u2026'


def _num(value, label='metric'):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f'{label} must be a finite number from executed solver evidence')
    return float(value)


def _fmt(value, suffix='', signed=False):
    if value is None:
        return 'Not supplied'
    value = _num(value)
    text = f'{value:+,.2f}' if signed else f'{value:,.2f}'
    if suffix == 'EUR':
        return 'EUR ' + text
    if suffix == '%':
        return text + '%'
    return text + (' ' + suffix if suffix else '')


def _rect(slide, x, y, width, height, color, outline=None, radius=False):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(color)
    if outline:
        shape.line.color.rgb = _rgb(outline)
        shape.line.width = Pt(0.7)
    else:
        shape.line.fill.background()
    if radius:
        shape.adjustments[0] = 0.06
    return shape


def _text(slide, text, x, y, width, height, size=16, color=INK, bold=False,
          align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(width), Inches(height))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.margin_left = frame.margin_right = 0
    frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = anchor
    for index, line in enumerate(_safe(text).split('\n')):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.alignment = align
        paragraph.space_before = paragraph.space_after = Pt(0)
        paragraph.line_spacing = 1.08
        paragraph.font.name = FONT
        paragraph.font.size = Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = _rgb(color)
    return shape


def _notes(slide, text):
    frame = slide.notes_slide.notes_text_frame
    if frame is not None:
        frame.text = _safe(text)


def _slide(prs, title, subtitle=''):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(WHITE)
    _rect(slide, 0, 0, WIDTH, 0.10, NAVY)
    _rect(slide, 0.57, 0.53, 0.07, 0.72, TEAL)
    _text(slide, _clip(title, 80), 0.80, 0.54, 11.85, 0.46, 27, NAVY, True)
    if subtitle:
        _text(slide, _clip(subtitle, 165), 0.81, 1.08, 11.83, 0.35, 11.5, MUTED)
    return slide


def _footer(slide, page, total, policy, dark=False):
    color = 'B7CDDC' if dark else MUTED
    _rect(slide, 0.62, 7.00, 12.06, 0.012, '355169' if dark else BORDER)
    _text(slide, _clip(f'AI SUPPLY PLANNER  |  SYNTHETIC SOLVER EVIDENCE  |  {policy}', 110),
          0.64, 7.12, 10.85, 0.18, 8.5, color)
    _text(slide, f'{page} / {total}', 11.75, 7.10, 0.91, 0.21, 9.5, color, align=PP_ALIGN.RIGHT)


def _table(slide, headers, rows, x, y, widths, height, size=11, numeric=()):
    graphic = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y),
                                     Inches(sum(widths)), Inches(height))
    table = graphic.table
    for column, width in zip(table.columns, widths):
        column.width = Inches(width)
    for row in table.rows:
        row.height = Inches(height / (len(rows) + 1))
    for row_index, values in enumerate([headers] + rows):
        for column_index, value in enumerate(values):
            cell = table.cell(row_index, column_index)
            cell.text = _safe(value)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(NAVY if row_index == 0 else (WHITE if row_index % 2 == 0 else LIGHT))
            cell.margin_left = cell.margin_right = Inches(0.07)
            cell.margin_top = cell.margin_bottom = Inches(0.025)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.RIGHT if column_index in numeric else PP_ALIGN.LEFT
                paragraph.space_before = paragraph.space_after = Pt(0)
                paragraph.line_spacing = 1.0
                paragraph.font.name = FONT
                paragraph.font.size = Pt(size)
                paragraph.font.bold = row_index == 0
                paragraph.font.color.rgb = _rgb(WHITE if row_index == 0 else INK)
    return table


def _bullets(slide, items, x, y, width, row_height=0.76, size=14):
    for index, item in enumerate(items):
        top = y + index * row_height
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(top + 0.09), Inches(0.08), Inches(0.08))
        dot.fill.solid()
        dot.fill.fore_color.rgb = _rgb(TEAL)
        dot.line.fill.background()
        _text(slide, _clip(item, 145), x + 0.20, top, width - 0.20, row_height - 0.09, size)


def _chart(slide, categories, series, x, y, width, height, percent=False, horizontal=False):
    data = CategoryChartData()
    data.categories = categories
    for label, values, _ in series:
        data.add_series(label, tuple(values))
    chart_type = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.LINE_MARKERS
    chart = slide.shapes.add_chart(chart_type, Inches(x), Inches(y), Inches(width), Inches(height), data).chart
    chart.has_title = False
    chart.has_legend = len(series) > 1
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.name = FONT
        chart.legend.font.size = Pt(10)
    chart.category_axis.tick_labels.font.name = FONT
    chart.category_axis.tick_labels.font.size = Pt(10)
    chart.category_axis.tick_labels.font.color.rgb = _rgb(MUTED)
    chart.category_axis.has_major_gridlines = False
    chart.value_axis.tick_labels.font.name = FONT
    chart.value_axis.tick_labels.font.size = Pt(10)
    chart.value_axis.tick_labels.font.color.rgb = _rgb(MUTED)
    chart.value_axis.tick_labels.number_format = '0.0"%"' if percent else '#,##0'
    chart.value_axis.minimum_scale = 0
    if percent:
        chart.value_axis.maximum_scale = 100
    chart.value_axis.has_major_gridlines = True
    chart.value_axis.major_gridlines.format.line.color.rgb = _rgb(BORDER)
    for index, (_, _, color) in enumerate(series):
        rendered = chart.series[index]
        rendered.format.line.color.rgb = _rgb(color)
        rendered.format.line.width = Pt(2.5)
        rendered.format.fill.solid()
        rendered.format.fill.fore_color.rgb = _rgb(color)
        if not horizontal:
            rendered.marker.style = XL_MARKER_STYLE.CIRCLE
            rendered.marker.size = 6
            rendered.marker.format.fill.solid()
            rendered.marker.format.fill.fore_color.rgb = _rgb(color)
            rendered.marker.format.line.color.rgb = _rgb(color)
    return chart


def _action_params(decision):
    def display(value):
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
        return str(value)
    return '; '.join(f'{key}={display(value)}' for key, value in decision.items() if key != 'type')


def _local_date(report):
    supplied = report.get('executed_at') or report.get('generated_at')
    try:
        stamp = datetime.fromisoformat(str(supplied).replace('Z', '+00:00')) if supplied else datetime.now(timezone.utc)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(ZoneInfo('Europe/Madrid')).strftime('%d %b %Y, %H:%M %Z')
    except (ValueError, TypeError, KeyError):
        return _clip(supplied or 'Date not supplied', 60)


def _commentary(report):
    text = report.get('ai_commentary') or report.get('commentary')
    narrative = str(report.get('report') or '')
    if not text and '## AI qualitative interpretation' in narrative:
        text = narrative.split('## AI qualitative interpretation', 1)[1]
    if not text and report.get('mode') in ('openai', 'ollama'):
        text = narrative
    if not text:
        return []
    candidates = []
    numeric_words = r'\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion|percent|percentage)\b'
    for line in str(text).splitlines():
        line = line.strip()
        if not line or line.startswith(('#', '|', 'Generated:', '**Scope:')):
            continue
        line = re.sub(r'^\s*(?:\d+[.)]|[-*])\s*', '', line)
        line = re.sub(r'\[([^]]+)\]\([^)]*\)', r'\1', line).replace('**', '').replace('`', '')
        for sentence in re.split(r'(?<=[.!?])\s+', line):
            if re.search(r'\d|[%\u20ac$]', sentence) or re.search(numeric_words, sentence, flags=re.I):
                continue
            if len(sentence.strip()) >= 24:
                candidates.append(_clip(sentence, 180))
    return list(dict.fromkeys(candidates))[:5]


def _cover(prs, evidence, report, baseline, final, stamp):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(NAVY)
    _rect(slide, 0, 0, 0.16, HEIGHT, TEAL)
    _text(slide, 'AI SUPPLY PLANNER  /  EXECUTIVE SCENARIO REPORT', 0.78, 0.67, 11.80, 0.30, 11, '80D3CB', True)
    _text(slide, 'European Supply Planning\nScenario decision brief', 0.77, 1.31, 11.70, 1.28, 34, WHITE, True)
    _text(slide, 'Measured optimization results, executed interventions and planning decisions for human review.',
          0.80, 2.85, 10.90, 0.52, 16, 'D1DFE8')
    cards = [('FINAL FILL RATE', _fmt(final['fill_rate_pct'], '%')),
             ('FINAL PHYSICAL COST', _fmt(final['physical_cost_eur'], 'EUR')),
             ('EXECUTED INTERVENTIONS', str(max(0, len(evidence['steps']) - 1)))]
    for index, (label, value) in enumerate(cards):
        x = 0.80 + index * 4.12
        _rect(slide, x, 3.75, 3.87, 1.23, '1C3A51', radius=True)
        _text(slide, label, x + 0.19, 3.95, 3.48, 0.21, 9.5, 'A7C9D8', True)
        _text(slide, _clip(value, 28), x + 0.19, 4.31, 3.48, 0.43, 24, WHITE, True)
    metadata = f'Run: {report.get("run_id") or "Scenario report"}  |  Case: {report.get("case_id") or "Final scenario"}\n'
    metadata += f'Policy: {evidence.get("policy", "Not supplied")}  |  Writer: {report.get("mode", "Not supplied")}  |  Executed: {stamp}'
    _text(slide, metadata, 0.82, 5.38, 11.66, 0.83, 11, 'C7D9E5')
    _text(slide, _clip(evidence.get('scenario_type', 'Synthetic supply-chain model'), 150) +
          '  |  Simulation results; no operational plan is approved or published.',
          0.82, 6.50, 11.60, 0.36, 10.5, 'B7CDDC')
    _notes(slide, 'Report provenance:\n' + json.dumps({key: report.get(key) for key in ('run_id', 'case_id', 'executed_at', 'mode', 'notice')},
                                                   ensure_ascii=False, indent=2) + '\nPolicy: ' + str(evidence.get('policy')))
    return slide


def _scorecard(prs, baseline, final):
    slide = _slide(prs, 'Baseline vs final scenario', 'Actual solver KPIs; deltas are final minus the same executed baseline.')
    for index, (label, key, unit) in enumerate(METRICS):
        x, y = 0.66 + (index % 2) * 6.18, 1.73 + (index // 2) * 2.03
        _rect(slide, x, y, 5.96, 1.80, LIGHT, radius=True)
        _text(slide, label.upper(), x + 0.23, y + 0.18, 5.48, 0.23, 11, MUTED, True)
        _text(slide, _fmt(final[key], unit if unit in ('%', 'EUR') else ''),
              x + 0.23, y + 0.60, 5.48, 0.50, 27, NAVY, True)
        _text(slide, 'Baseline: ' + _fmt(baseline[key], unit if unit in ('%', 'EUR') else ''),
              x + 0.23, y + 1.27, 3.35, 0.29, 11.5, MUTED)
        delta = final[key] - baseline[key]
        favorable = delta >= 0 if key == 'fill_rate_pct' else delta <= 0
        delta_text = _fmt(delta, 'pp' if unit == '%' else ('EUR' if unit == 'EUR' else 'cases'), signed=True)
        _text(slide, delta_text, x + 3.12, y + 1.25, 2.60, 0.33, 12.5,
              GREEN if favorable else AMBER, True, PP_ALIGN.RIGHT)
    observed = ('Measured fill-rate change: ' + _fmt(final['fill_rate_pct'] - baseline['fill_rate_pct'], 'pp', True) +
                '. Modeled physical-cost change: ' + _fmt(final['physical_cost_eur'] - baseline['physical_cost_eur'], 'EUR', True) + '.')
    _rect(slide, 0.67, 6.14, 12.05, 0.54, 'E5F3F0', radius=True)
    _text(slide, observed, 0.88, 6.28, 11.60, 0.28, 12.5, GREEN)
    _notes(slide, 'Numbers are taken only from the first and final executed evidence steps.\n' +
           json.dumps({'baseline': baseline, 'final': final}, ensure_ascii=False, indent=2))


def _progression(prs, steps):
    slide = _slide(prs, 'Measured scenario progression', 'Each point is a completed mathematical solver step; step zero is the unmodified baseline.')
    categories = ['Baseline' if index == 0 else str(step.get('step', index)) for index, step in enumerate(steps)]
    _text(slide, 'FILL RATE (%)', 0.86, 1.74, 5.65, 0.28, 12, MUTED, True)
    _text(slide, 'PHYSICAL COST (EUR)', 7.03, 1.74, 5.60, 0.28, 12, MUTED, True)
    _chart(slide, categories, [('Fill rate', [step['fill_rate_pct'] for step in steps], TEAL)],
           0.64, 2.11, 6.03, 4.12, percent=True)
    _chart(slide, categories, [('Physical cost', [step['physical_cost_eur'] for step in steps], NAVY)],
           6.80, 2.11, 5.98, 4.12)
    _text(slide, 'Native editable charts. Exact step KPIs and executed inputs are listed on the following slide.',
          0.83, 6.45, 11.90, 0.32, 11, MUTED)
    _notes(slide, 'Chart data is the exact supplied solver evidence, not an AI forecast.\n' +
           json.dumps([{key: step.get(key) for key in ('step', 'label', 'fill_rate_pct', 'physical_cost_eur')}
                       for step in steps], ensure_ascii=False, indent=2))


def _interventions(prs, steps):
    slide = _slide(prs, 'Executed interventions', 'Inputs were applied sequentially. Fill-rate deltas compare each completed step with the preceding step.')
    rows = []
    for index, step in enumerate(steps[1:], 1):
        decision = step.get('decision') or {}
        rows.append([str(step.get('step', index)),
                     _clip(step.get('label') or str(decision.get('type', 'Intervention')).replace('_', ' ').title(), 48),
                     _clip(_action_params(decision), 128),
                     _fmt(step['fill_rate_pct'], '%'),
                     _fmt(step['fill_rate_pct'] - steps[index - 1]['fill_rate_pct'], '', True),
                     _fmt(step['physical_cost_eur'])])
    if not rows:
        rows = [['0', 'Baseline only', 'No intervention was executed.', _fmt(steps[0]['fill_rate_pct'], '%'),
                 _fmt(0, '', True), _fmt(steps[0]['physical_cost_eur'])]]
    height = min(4.80, 0.58 * (len(rows) + 1))
    _table(slide, ['Step', 'Intervention', 'Solver parameters', 'Fill rate', '\u0394 pp', 'Physical cost EUR'],
           rows, 0.66, 1.76, [0.48, 1.86, 5.10, 1.00, 0.83, 2.79], height,
           size=10.4 if len(rows) > 5 else 11.3, numeric=(0, 3, 4, 5))
    _text(slide, 'Parameter labels may be shortened to fit. Full action dictionaries and exact values are retained in the speaker notes.',
          0.82, 6.60, 11.85, 0.30, 10.2, MUTED)
    _notes(slide, 'Full executed action sequence and step evidence:\n' +
           json.dumps(steps, ensure_ascii=False, indent=2))


def _markets(prs, baseline, final):
    before = baseline.get('service_by_market') or {}
    after = final.get('service_by_market') or {}
    markets = sorted(set(before) | set(after),
                     key=lambda market: (-abs(float(after.get(market, {}).get('fill_rate', 0)) -
                                                   float(before.get(market, {}).get('fill_rate', 0))), str(market)))
    pages = [markets[index:index + 20] for index in range(0, min(40, len(markets)), 20)] or [[]]
    for page_index, page in enumerate(pages, 1):
        title = 'Market service effects' + (f' | {page_index} of {len(pages)}' if len(pages) > 1 else '')
        slide = _slide(prs, title, 'Markets ranked by absolute fill-rate change. Values are measured solver outcomes, not order-level OTIF.')
        if not page:
            _text(slide, 'No market-level service results were supplied in the executed evidence.',
                  0.86, 2.15, 11.60, 0.90, 20, MUTED)
        else:
            rows = []
            for market in page:
                a, b = before.get(market, {}), after.get(market, {})
                a_fill, b_fill = a.get('fill_rate'), b.get('fill_rate')
                delta = b_fill - a_fill if a_fill is not None and b_fill is not None else None
                rows.append([_clip(market, 43), _fmt(a_fill, '%'), _fmt(b_fill, '%'),
                             _fmt(delta, '', True), _fmt(a.get('shortage')), _fmt(b.get('shortage'))])
            _table(slide, ['Market', 'Baseline %', 'Final %', '\u0394 pp', 'Unmet before', 'Unmet after'],
                   rows, 0.66, 1.73, [3.45, 1.40, 1.40, 1.08, 2.23, 2.50],
                   min(4.96, 0.37 * (len(rows) + 1)), size=10.2 if len(rows) > 14 else 11.6,
                   numeric=(1, 2, 3, 4, 5))
            caption = f'{len(markets)} markets in source evidence. Unmet quantities are modeled shortage cases.'
            if len(markets) > 40:
                caption += ' Largest forty changes shown; all markets remain in the source notes.'
            _text(slide, caption, 0.83, 6.73, 11.90, 0.23, 9.5, MUTED)
        _notes(slide, 'Full baseline and final market service evidence:\n' +
               json.dumps({'baseline': before, 'final': after}, ensure_ascii=False, indent=2))


def _production(prs, baseline, final):
    slide = _slide(prs, 'Production footprint', 'Plant quantities and utilization use the production metrics reported by the executed solver.')
    before = baseline.get('production_utilization') or {}
    after = final.get('production_utilization') or {}
    plants = sorted(after, key=lambda plant: -float(after[plant].get('produced') or 0))[:10]
    chart_plants = [plant for plant in plants[:8]
                    if before.get(plant, {}).get('produced') is not None and after[plant].get('produced') is not None]
    if chart_plants:
        _text(slide, 'PRODUCTION VOLUME', 0.85, 1.73, 5.90, 0.27, 12, MUTED, True)
        _chart(slide, chart_plants,
               [('Baseline', [before[plant]['produced'] for plant in chart_plants], NAVY),
                ('Final', [after[plant]['produced'] for plant in chart_plants], TEAL)],
               0.63, 2.13, 6.02, 4.07, horizontal=True)
    else:
        _text(slide, 'Comparable plant production data was not supplied.', 0.90, 2.50, 5.45, 1.0, 20, MUTED)
    if plants:
        rows = [[_clip(plant, 23), _fmt(after[plant].get('produced')),
                 _fmt(after[plant].get('capacity')), _fmt(after[plant].get('utilization_percent'), '%')]
                for plant in plants]
        _table(slide, ['Plant', 'Produced', 'Capacity', 'Utilization'], rows, 6.95, 1.80,
               [1.32, 1.48, 1.48, 1.31], min(4.53, 0.56 * (len(rows) + 1)), size=10.2, numeric=(1, 2, 3))
    else:
        _text(slide, 'Plant utilization was not included in the report evidence.', 7.0, 2.50, 5.44, 1.0, 18, MUTED)
    _text(slide, 'Capacity is the solver\'s reported basis. Per-SKU production bounds differ from shared labor and component constraints.',
          0.83, 6.43, 11.95, 0.39, 10.6, MUTED)
    _notes(slide, 'Exact production metrics; no utilization or capacity values are estimated.\n' +
           json.dumps({'baseline': before, 'final': after}, ensure_ascii=False, indent=2))


def _limits(prs, evidence, baseline, final):
    slide = _slide(prs, 'Trade-offs and model limits', 'Use measured differences to frame a planning decision; verify operational assumptions before committing.')
    _rect(slide, 0.67, 1.73, 6.00, 4.95, LIGHT, radius=True)
    _rect(slide, 6.88, 1.73, 5.78, 4.95, 'EEF6F5', radius=True)
    _text(slide, 'OBSERVED SCENARIO DIFFERENCES', 0.92, 1.98, 5.47, 0.30, 12, NAVY, True)
    _text(slide, 'INTERPRETATION AND CONTROLS', 7.12, 1.98, 5.25, 0.30, 12, NAVY, True)
    observed = [
        'Fill-rate change: ' + _fmt(final['fill_rate_pct'] - baseline['fill_rate_pct'], 'pp', True) + '.',
        'Physical-cost change: ' + _fmt(final['physical_cost_eur'] - baseline['physical_cost_eur'], 'EUR', True) + '.',
        'Shortage change: ' + _fmt(final['shortage_cases'] - baseline['shortage_cases'], 'cases', True) + '.',
    ]
    action_types = {str((step.get('decision') or {}).get('type', '')) for step in evidence['steps'][1:]}
    if 'demand_change' in action_types:
        observed.append('Demand inputs were changed. Review the altered service denominator alongside shortage and cost.')
    if 'opening_inventory' in action_types:
        observed.append('Opening stock was edited. Additional inventory assumes stock availability and excludes acquisition cost.')
    if 'lane_cost' in action_types:
        observed.append('Transport tariffs were edited as planning assumptions; confirm commercial availability before action.')
    observed = observed[:5]
    controls = ['Synthetic scenario results are not actual PepsiCo operational performance.',
                'Fill rate measures modeled volume service; customer order-level OTIF is not calculated.',
                'Physical cost excludes shortage penalty weights and should be assessed with service outcomes.',
                'Safety stock is a terminal target. Opening inventory additions exclude procurement cost.',
                'Optimization does not approve or publish an operational plan. Human review remains required.']
    _bullets(slide, observed, 0.94, 2.54, 5.39, row_height=0.76, size=13.0)
    _bullets(slide, controls, 7.14, 2.52, 5.20, row_height=0.75, size=12.4)
    _notes(slide, 'Model warning supplied by the executed assessment:\n' + str(evidence.get('warning') or 'Not supplied'))


def _review(prs, evidence, report):
    commentary = _commentary(report)
    title = 'AI planning commentary' if commentary else 'Planner review'
    subtitle = ('Qualitative excerpts from the supplied narrative; numerical findings are taken from the solver evidence slides.'
                if commentary else 'Recommended review steps before a planning scenario becomes an operational decision.')
    slide = _slide(prs, title, subtitle)
    items = commentary or [
        'Confirm intervention parameters with the plant, distribution and market planning owners.',
        'Review market-level service changes together with the modeled physical and freight costs.',
        'Validate inventory availability, transport tariffs and manufacturing input assumptions.',
        'Retain the executed snapshot as the reference when evaluating another combination.',
        'Obtain the required human approval before changing any operational plan.',
    ]
    _bullets(slide, items, 0.86, 1.92, 7.42, row_height=0.86, size=16)
    _rect(slide, 8.82, 1.80, 3.84, 4.67, LIGHT, radius=True)
    _text(slide, 'REVIEW BEFORE ACTION', 9.04, 2.03, 3.39, 0.32, 12, NAVY, True)
    _text(slide, 'Report writer: ' + _clip(report.get('mode', 'Not supplied'), 40),
          9.04, 2.56, 3.37, 0.55, 12, MUTED)
    _bullets(slide, ['Confirm selected inputs.', 'Check affected markets.', 'Review modeled cost and service.', 'Record the chosen planning decision.'],
             9.05, 3.17, 3.26, row_height=0.65, size=12)
    _text(slide, _clip(report.get('notice') or 'Source narrative and full execution evidence are retained in the speaker notes.', 180),
          0.83, 6.51, 11.85, 0.38, 10.4, MUTED)
    _notes(slide, 'Full source report narrative (unabridged):\n' + str(report.get('report') or '') +
           '\n\nFull immutable solver evidence:\n' + json.dumps(evidence, ensure_ascii=False, indent=2) +
           '\n\nReport metadata:\n' + json.dumps({key: value for key, value in report.items()
                                                  if key not in ('report', 'evidence', 'presentation')},
                                                 ensure_ascii=False, indent=2, default=str))


def create_powerpoint_report(report: dict) -> dict:
    """Return the original report plus an editable PPTX generated in memory.

    This is a formatter: it cannot rerun optimization or call any AI provider.
    Presentation numbers are read solely from the supplied execution evidence.
    """
    if not isinstance(report, dict) or not isinstance(report.get('evidence'), dict):
        raise ValueError('Executed solver report evidence is required for PowerPoint export')
    evidence = report['evidence']
    steps = evidence.get('steps')
    if not isinstance(steps, list) or not 1 <= len(steps) <= 9:
        raise ValueError('PowerPoint requires a baseline and at most eight executed interventions')
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError('Each report evidence step must be an object')
        for _, key, _ in METRICS:
            _num(step.get(key), key)
    baseline, final = steps[0], steps[-1]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(WIDTH), Inches(HEIGHT)
    prs.core_properties.title = 'European Supply Planning - Scenario Decision Brief'
    prs.core_properties.subject = 'Executed synthetic supply-planning solver evidence'
    prs.core_properties.author = 'AI Supply Planner'
    prs.core_properties.keywords = 'Supply planning, solver evidence, scenario comparison'
    _cover(prs, evidence, report, baseline, final, _local_date(report))
    _scorecard(prs, baseline, final)
    _progression(prs, steps)
    _interventions(prs, steps)
    _markets(prs, baseline, final)
    _production(prs, baseline, final)
    _limits(prs, evidence, baseline, final)
    _review(prs, evidence, report)
    if len(prs.slides) > 9:
        raise ValueError('Executive presentation exceeds the nine-slide limit')
    for index, slide in enumerate(prs.slides, 1):
        _footer(slide, index, len(prs.slides), str(evidence.get('policy', 'Not supplied')), dark=index == 1)
    stream = BytesIO()
    prs.save(stream)
    run = str(report.get('run_id') or evidence.get('policy') or 'scenario')
    case = str(report.get('case_id') or 'final')
    slug = re.sub(r'[^A-Za-z0-9._-]+', '_', run + '_' + case).strip('._')[:115] or 'scenario'
    filename = 'Supply_Planning_' + slug + '.pptx'
    return {**report, 'format': 'pptx', 'presentation': {
        'filename': filename, 'mime_type': MIME_TYPE,
        'content_base64': base64.b64encode(stream.getvalue()).decode('ascii'),
        'slide_count': len(prs.slides),
    }}

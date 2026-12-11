# dose_polysubstance_dashboard.py — DOSE polysubstance co-occurrence dashboard

from pathlib import Path
import pandas as pd
import numpy as np
import dash_bootstrap_components as dbc
from dash import dcc, html, Input, Output, callback
from cache_config import cache
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio

from theme import register_template
from db_utils import execute_query
from dashboard_utils import (
    apply_year_filter,
    make_kpi_card,
    make_left_sidebar,
    make_right_summary_tables_col,
    compute_last_updated_value,
    compute_adaptive_horizontal_bar_height,
    make_filters_card,
    dropdown_filter,
    sort_opts,
    statewide_first,
    apply_county_filter,
    county_output_should_include_statewide,
    append_statewide_aggregate_rows,
    format_count_display,
    build_suppressed_percentage_columns,
    format_display_list,
    wrap_axis_label,
    apply_standard_single_series_bar_trace,
    apply_standard_bar_layout,
    apply_standard_line_layout,
    apply_standard_non_axis_layout,
    build_summary_count_table,
    load_sql_query,
)

register_template()

# ---------- DB → DataFrame ----------
def load_df():
    """Load DOSE polysubstance data from the database."""
    sql = load_sql_query("load_dose_polysubstance_data")
    df = execute_query(sql)
    
    if df.empty:
        raise RuntimeError("Query returned 0 rows. Check DB and queries.sql.")
    
    # Clean up text columns
    want_obj = ["county", "hawaii_residency", "age_group", "sex", "substance", "race_ethnicity"]
    for c in want_obj:
        if c in df.columns:
            df[c] = (
                df[c].astype(str).str.strip()
                .replace({"nan": np.nan, "None": np.nan})
                .fillna("Unknown")
            )
    
    # Make year numeric
    if "year" in df.columns:
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    
    print(f"[load_df] DOSE polysubstance rows={len(df):,}  cols={list(df.columns)}")
    return df


# ---------- Helper functions ----------
def apply_filter(frame: pd.DataFrame, col: str, val) -> pd.DataFrame:
    """Apply a filter to a column."""
    if val is None or (isinstance(val, (list, tuple)) and len(val) == 0):
        return frame.copy()
    if isinstance(val, (list, tuple)):
        return frame[frame[col].isin(val)].copy()
    return frame[frame[col] == val].copy()


def records_matching_selected_substances(frame: pd.DataFrame, selected_values) -> pd.DataFrame:
    """
    Return rows from records that contain ANY of the selected substances.
    This keeps all rows for those records (including co-occurring substances).
    """
    if not selected_values:
        return frame.copy()
    
    if not {"record_id", "substance"}.issubset(frame.columns):
        return frame.iloc[0:0].copy()
    
    selected = [str(v).strip() for v in selected_values if str(v).strip()]
    if not selected:
        return frame.copy()
    
    # Find records that contain any of the selected substances
    selected_set = set(selected)
    matched_ids = frame[frame["substance"].astype(str).isin(selected_set)]["record_id"].unique()
    
    # Return all rows for those records (including co-occurring substances)
    return frame[frame["record_id"].isin(matched_ids)].copy()


def build_sunburst_cooccurrence_data(df):
    """Build Primary -> Also Found rows for sunburst co-occurrence visualization."""
    results = []
    grouped = df.groupby("record_id")["substance"].unique()
    for record_id, substances in grouped.items():
        for i in range(len(substances)):
            for j in range(len(substances)):
                if i != j:
                    results.append({
                        "record_id": record_id,
                        "Primary": substances[i],
                        "Also Found": substances[j],
                    })
    
    if not results:
        # Return empty DataFrame with proper columns
        return pd.DataFrame(columns=['record_id', 'Primary', 'Also Found'])
    
    return pd.DataFrame(results)


def build_cooccurrence_data(df):
    """Build data for bar chart showing co-occurrence percentages."""
    results = []
    
    for primary_substance in df['substance'].unique():
        records = df[df['substance'] == primary_substance]['record_id'].unique()
        total = len(records)
        
        if total == 0:
            continue
        
        for other_substance in df['substance'].unique():
            if other_substance != primary_substance:
                count = df[
                    (df['record_id'].isin(records)) & 
                    (df['substance'] == other_substance)
                ]['record_id'].nunique()
                
                results.append({
                    'Primary': primary_substance,
                    'Also Found': other_substance,
                    'Percentage': (count / total) * 100,
                    'Count': count,
                    'Total': total
                })
    
    if not results:
        # Return empty DataFrame with proper columns
        return pd.DataFrame(columns=['Primary', 'Also Found', 'Percentage', 'Count', 'Total'])
    
    return pd.DataFrame(results)


# Load data
df_raw = load_df()
last_updated_value = compute_last_updated_value(df_raw)

# Build filter options
def opts(values):
    return [{"label": v, "value": v} for v in values]

substance_opts = sort_opts(df_raw["substance"]) if "substance" in df_raw.columns else []
county_opts = sort_opts(df_raw["county"]) if "county" in df_raw.columns else []
age_opts = sort_opts(df_raw["age_group"]) if "age_group" in df_raw.columns else []
sex_opts = sort_opts(df_raw["sex"]) if "sex" in df_raw.columns else []
race_ethnicity_opts = sort_opts(df_raw["race_ethnicity"]) if "race_ethnicity" in df_raw.columns else []
year_opts = sort_opts(df_raw["year"]) if "year" in df_raw.columns else []
residency_opts = sort_opts(df_raw["hawaii_residency"]) if "hawaii_residency" in df_raw.columns else []

kpi_total = df_raw["record_id"].nunique() if "record_id" in df_raw.columns else 0

from section_texts import SECTION_TEXTS
dose_polysubstance_sidebar_text = SECTION_TEXTS.get("dose-polysubstance", [])

# Filters card
filters_card = make_filters_card(
    card_id="dose-polysubstance-filters",
    title="Filter Data",
    filters=[
        dropdown_filter("Substance Type", "dose-polysubstance-substance-filter", options=opts(substance_opts), multi=True, placeholder="All"),
        dropdown_filter("Calendar Year", "dose-polysubstance-year-filter", options=opts(year_opts), multi=True, placeholder="All"),
        dropdown_filter("County", "dose-polysubstance-county-filter", options=opts(county_opts), multi=True, placeholder="All"),
        dropdown_filter("Age Group", "dose-polysubstance-age-filter", options=opts(age_opts), multi=True, placeholder="All"),
        dropdown_filter("Sex", "dose-polysubstance-sex-filter", options=opts(sex_opts), multi=True, placeholder="All"),
        dropdown_filter("Race/Ethnicity", "dose-polysubstance-race-filter", options=opts(race_ethnicity_opts), multi=True, placeholder="All"),
        dropdown_filter("Hawaii Resident", "dose-polysubstance-residency-filter", options=opts(residency_opts), multi=True, placeholder="All"),
    ],
)

# ---------- UI Layout ----------
skip_link = html.A(
    "Skip to filters",
    href="#dose-polysubstance-filters",
    className="visually-hidden-focusable",
    tabIndex=0
)

kpi_card = make_kpi_card(
    label="DOSE Polysubstance Records",
    count_id="dose-polysubstance-kpi-total",
)

reset_filters_button = dbc.Button(
    "Reset All Filters",
    id="dose-polysubstance-reset-filters-btn",
    color="secondary",
    outline=True,
    className="w-100 mb-3",
    n_clicks=0,
)


def layout():
    """Build the DOSE polysubstance dashboard layout."""
    
    left_col = make_left_sidebar(
        kpi_card,
        reset_filters_button,
        filters_card,
        helper_text=dose_polysubstance_sidebar_text,
        #last_updated_value=last_updated_value,
        last_updated_value='Dec. 31, 2025',
        xs=12,
        md=3,
    )
    
    def graph_panel(graph_id: str, height_px: str | None = None):
        return html.Div(
            [
                dcc.Graph(
                    id=graph_id,
                    style=({"height": height_px, "width": "100%"} if height_px else {"width": "100%"}),
                    config={"displayModeBar": True, "displaylogo": False},
                ),
            ],
            className="mb-4",
            style={"overflow": "visible"},
        )

    center_col = dbc.Col([
        graph_panel("dose-polysubstance-sunburst", "760px"),
        html.P("Sunburst chart showing substance co-occurrence patterns.", className="visually-hidden"),

        graph_panel("dose-polysubstance-substance-bar"),
        html.P("Bar chart showing DOSE discharges by substance type.", className="visually-hidden"),
    ], xs=12, md=8)

    left_middle_col = dbc.Col([
        dbc.Row([left_col, center_col], className="g-3"),
        dbc.Row([
            dbc.Col([
                graph_panel("dose-polysubstance-year-line", "400px"),
                html.P("Line chart showing yearly DOSE discharges by substance.", className="visually-hidden"),

                graph_panel("dose-polysubstance-county-line", "400px"),
                html.P("Line chart showing yearly DOSE discharges by county.", className="visually-hidden"),
            ], xs=12, md=12),
        ], className="g-3 mt-0"),
    ], xs=12, md=9)

    cooccurrence_full_row = dbc.Col([
        graph_panel("dose-polysubstance-cooccurrence-bar", "560px"),
        html.P("Bar chart showing co-occurrence percentages for selected substance.", className="visually-hidden"),
    ], xs=12, md=12)
    
    right_col = make_right_summary_tables_col([
        ("County", "dose-polysubstance-table-county"),
        ("Age Group", "dose-polysubstance-table-age"),
        ("Sex", "dose-polysubstance-table-sex"),
        ("Race/Ethnicity", "dose-polysubstance-table-race"),
        ("Hawaii Resident", "dose-polysubstance-table-residency"),
        ("Year", "dose-polysubstance-table-year"),
    ], xs=12, md=3)
    
    return dbc.Container([
        skip_link,
        html.Div(
            [
                dbc.Row([left_middle_col, right_col], className="g-3"),
                dbc.Row([cooccurrence_full_row], className="g-3 mt-0"),
            ],
            id="dose-polysubstance-section",
        ),
        html.Hr(className="my-5"),
        html.P(
            "This section analyzes polysubstance patterns in DOSE (Drug Overdose Surveillance and Epidemiology) data, "
            "showing which substances commonly occur together in overdose events.",
            className="mt-4 text-muted small"
        ),
    ], fluid=True, className="p-2")


layout = layout()

# ---------- Callbacks ----------
@callback(
    Output("dose-polysubstance-substance-filter", "value"),
    Output("dose-polysubstance-year-filter", "value"),
    Output("dose-polysubstance-county-filter", "value"),
    Output("dose-polysubstance-age-filter", "value"),
    Output("dose-polysubstance-sex-filter", "value"),
    Output("dose-polysubstance-race-filter", "value"),
    Output("dose-polysubstance-residency-filter", "value"),
    Input("dose-polysubstance-reset-filters-btn", "n_clicks"),
    prevent_initial_call=True,
)
@cache.memoize(timeout=86400)
def reset_filters(_n_clicks):
    return None, None, None, None, None, None, None


@callback(
    Output("dose-polysubstance-kpi-total", "children"),
    Output("dose-polysubstance-substance-bar", "figure"),
    Output("dose-polysubstance-year-line", "figure"),
    Output("dose-polysubstance-county-line", "figure"),
    Output("dose-polysubstance-sunburst", "figure"),
    Output("dose-polysubstance-cooccurrence-bar", "figure"),
    Output("dose-polysubstance-table-county", "children"),
    Output("dose-polysubstance-table-age", "children"),
    Output("dose-polysubstance-table-sex", "children"),
    Output("dose-polysubstance-table-race", "children"),
    Output("dose-polysubstance-table-residency", "children"),
    Output("dose-polysubstance-table-year", "children"),
    Input("dose-polysubstance-substance-filter", "value"),
    Input("dose-polysubstance-year-filter", "value"),
    Input("dose-polysubstance-county-filter", "value"),
    Input("dose-polysubstance-age-filter", "value"),
    Input("dose-polysubstance-sex-filter", "value"),
    Input("dose-polysubstance-race-filter", "value"),
    Input("dose-polysubstance-residency-filter", "value"),
)
@cache.memoize(timeout=86400)
def update_dashboard(substance, year, county, age, sex, race, residency):
    """Update all visualizations based on filter selections."""
    
    # Apply filters
    df = df_raw.copy()
    
    # For polysubstance dashboard, we need to handle substance filter specially:
    # Keep all rows for records that contain the selected substance(s)
    has_substance_filter = substance is not None and len(substance) > 0
    if has_substance_filter and "substance" in df.columns:
        df = records_matching_selected_substances(df, substance)
    
    # Apply other filters normally
    if "year" in df.columns:
        df = apply_year_filter(df, "year", year)
    if "county" in df.columns:
        df = apply_county_filter(df, county)
    if "age_group" in df.columns:
        df = apply_filter(df, "age_group", age)
    if "sex" in df.columns:
        df = apply_filter(df, "sex", sex)
    if "race_ethnicity" in df.columns:
        df = apply_filter(df, "race_ethnicity", race)
    if "hawaii_residency" in df.columns:
        df = apply_filter(df, "hawaii_residency", residency)
    
    include_statewide_county_outputs = county_output_should_include_statewide(county)
    
    # KPI
    filter_total = df["record_id"].nunique()
    kpi_display = format_count_display(filter_total)
    
    # Substance bar chart - show all or co-occurring
    if has_substance_filter:
        # Show co-occurring substances (exclude the selected ones)
        cooccur_df = df[~df['substance'].isin(substance)]
        by_substance = (
            cooccur_df.groupby("substance")["record_id"].nunique()
            .reset_index(name="count")
            .sort_values("count", ascending=True)
        )
        chart_title_suffix = f" (co-occurring with {format_display_list(substance)})"
    else:
        # Show all substances
        by_substance = (
            df.groupby("substance")["record_id"].nunique()
            .reset_index(name="count")
            .sort_values("count", ascending=True)
        )
        chart_title_suffix = ""
    
    by_substance["substance_label"] = by_substance["substance"].apply(wrap_axis_label)
    by_substance["display_count"] = by_substance["count"].apply(format_count_display)
    
    substance_bar = px.bar(
        by_substance,
        x="count",
        y="substance_label",
        text="display_count",
        labels={"count": "Number of Records", "substance_label": "Substance"},
    )
    apply_standard_single_series_bar_trace(substance_bar)
    apply_standard_bar_layout(
        substance_bar,
        title=f"DOSE Discharges by Substance Type{chart_title_suffix}",
    )
    
    # Year line chart - by polysubstance or co-occurring
    if {"year", "substance"}.issubset(df.columns):
        if has_substance_filter:
            # Show co-occurring substances (exclude the selected ones)
            year_df = df[~df['substance'].isin(substance)]
        else:
            year_df = df.copy()
        
        by_year_substance = (
            year_df.groupby(["year", "substance"])["record_id"].nunique()
            .reset_index(name="count")
        )
        
        substances = sort_opts(year_df["substance"])
        if substances:
            by_year_substance["substance"] = pd.Categorical(
                by_year_substance["substance"], categories=substances, ordered=True
            )
        
        year_line = px.line(
            by_year_substance,
            x="year",
            y="count",
            color="substance",
            markers=True,
            labels={"year": "Year", "count": "Records", "substance": "Substance"},
        )
        year_line.update_traces(
            hovertemplate="Year %{x}<br>Substance: %{fullData.name}<br>%{y:,} records<extra></extra>"
        )
        apply_standard_line_layout(
            year_line,
            title=(
                f"Yearly DOSE Discharges by Substance{chart_title_suffix}"
                if has_substance_filter else "Yearly DOSE Discharges by Substance"
            ),
        )
    else:
        year_line = px.line()
        apply_standard_line_layout(year_line, title="Yearly DOSE Discharges by Substance")
    
    # County line chart
    if {"year", "county"}.issubset(df.columns):
        by_year_county = (
            df.groupby(["year", "county"])["record_id"].nunique()
            .reset_index(name="count")
        )
        
        counties = sort_opts(df["county"])
        if counties:
            by_year_county["county"] = pd.Categorical(
                by_year_county["county"], categories=counties, ordered=True
            )
        
        county_line = px.line(
            by_year_county,
            x="year",
            y="count",
            color="county",
            markers=True,
            labels={"year": "Year", "count": "Records", "county": "County"},
        )
        county_line.update_traces(
            hovertemplate="Year %{x}<br>County: %{fullData.name}<br>%{y:,} records<extra></extra>"
        )
        apply_standard_line_layout(
            county_line,
            title=(
                "Yearly DOSE Discharges by County"
                + (f" (co-occurring with {format_display_list(substance)})" if has_substance_filter else "")
            ),
        )
    else:
        county_line = px.line()
        apply_standard_line_layout(county_line, title="Yearly DOSE Discharges by County")
    
    # Sunburst
    aggregate_children = {
        "Any Opioid Overdose": {"Fentanyl Overdose", "Heroin Overdose"},
        "Any Stimulant Overdose": {"Methamphetamine Overdose", "Cocaine Overdose"},
    }
    aggregate_substances = set(aggregate_children.keys())
    substance_parents = {
        child: parent
        for parent, children in aggregate_children.items()
        for child in children
    }

    def format_sunburst_count(val: int, suppress: bool = True) -> str:
        count = int(val)
        if suppress and count < 10:
            return "<10*"
        return f"{count:,}"

    selected_values = (
        [str(v).strip() for v in substance if str(v).strip()]
        if isinstance(substance, (list, tuple, set))
        else ([str(substance).strip()] if substance else [])
    )

    if selected_values:
        selected_label = selected_values[0] if len(selected_values) == 1 else format_display_list(selected_values)
        selected_label_wrapped = wrap_axis_label(selected_label, max_len=28)
        selected_set = set(selected_values)

        excluded_outer = set(selected_set) | aggregate_substances
        for selected in selected_set:
            excluded_outer |= aggregate_children.get(selected, set())

        cohort_records = df.drop_duplicates(subset=["record_id", "substance"])
        outer_counts = (
            cohort_records.groupby("substance")["record_id"]
            .nunique()
            .sort_values(ascending=False)
        )
        outer_counts = outer_counts[~outer_counts.index.astype(str).isin(excluded_outer)]

        if outer_counts.empty:
            sunburst_fig = go.Figure().add_annotation(
                text="No co-occurrence data available", showarrow=False
            )
            apply_standard_non_axis_layout(sunburst_fig, title="Substance Co-occurrence Sunburst")
        else:
            root_value = float(outer_counts.sum())
            root_unique = int(df["record_id"].nunique())
            ids = ["root"]
            labels = [selected_label_wrapped]
            parents = [""]
            values = [root_value]
            customdata = [[format_sunburst_count(root_unique, suppress=False), selected_label, selected_label]]

            min_label_share = 0.04

            def compact_label(value: str, max_chars: int = 12) -> str:
                text = str(value).strip()
                if len(text) <= max_chars:
                    return text
                return text[: max_chars - 3].rstrip() + "..."

            for sub_name, raw_count in outer_counts.items():
                ids.append(f"sub::{sub_name}")
                scaled_value = float(raw_count)
                show_label = (scaled_value / root_value) >= min_label_share if root_value else False
                label_text = sub_name if show_label else compact_label(sub_name)
                labels.append(wrap_axis_label(label_text, max_len=20))
                parents.append("root")
                values.append(scaled_value)
                customdata.append([format_sunburst_count(raw_count, suppress=True), selected_label, str(sub_name)])

            sunburst_fig = go.Figure(go.Sunburst(
                ids=ids,
                labels=labels,
                parents=parents,
                values=values,
                customdata=customdata,
                branchvalues="total",
                insidetextorientation="horizontal",
                hovertemplate=(
                    "<b>%{customdata[2]}</b><br>"
                    "Records: %{customdata[0]}<br>"
                    "Cohort: %{customdata[1]}<extra></extra>"
                ),
            ))
            apply_standard_non_axis_layout(
                sunburst_fig,
                title=f"Substance Co-occurrence Sunburst (co-occurring with {format_display_list(selected_values)})",
            )
            sunburst_fig.update_layout(uniformtext_minsize=8, uniformtext_mode="show")
    else:
        sunburst_data = build_sunburst_cooccurrence_data(df)
        if sunburst_data.empty:
            sunburst_fig = go.Figure().add_annotation(
                text="No co-occurrence data available", showarrow=False
            )
            apply_standard_non_axis_layout(sunburst_fig, title="Substance Co-occurrence Sunburst")
        else:
            agg = (
                sunburst_data.groupby(["Primary", "Also Found"])["record_id"]
                .nunique()
                .reset_index(name="count")
            )

            def should_exclude_outer(row):
                primary = str(row["Primary"])
                also_found = str(row["Also Found"])
                if also_found in aggregate_substances:
                    return True
                return also_found in aggregate_children.get(primary, set())

            agg = agg[~agg.apply(should_exclude_outer, axis=1)]

            if agg.empty:
                sunburst_fig = go.Figure().add_annotation(
                    text="No co-occurrence data available", showarrow=False
                )
                apply_standard_non_axis_layout(sunburst_fig, title="Substance Co-occurrence Sunburst")
            else:
                sunburst_fig = px.sunburst(
                    agg,
                    path=["Primary", "Also Found"],
                    values="count",
                    labels={"count": "Records", "Primary": "Primary Substance", "Also Found": "Co-occurring Substance"},
                )
                unique_by_substance = (
                    df.groupby("substance")["record_id"].nunique().to_dict()
                )
                trace = sunburst_fig.data[0]
                hover_counts = [
                    [
                        format_sunburst_count(
                            unique_by_substance.get(label, val) if parent == "" else val,
                            suppress=(parent != ""),
                        )
                    ]
                    for label, parent, val in zip(trace.labels, trace.parents, trace.values)
                ]
                sunburst_fig.update_traces(
                    customdata=hover_counts,
                    hovertemplate="<b>%{label}</b><br>Records: %{customdata[0]}<extra></extra>",
                )
                apply_standard_non_axis_layout(sunburst_fig, title="Substance Co-occurrence Sunburst")
                sunburst_fig.update_layout(uniformtext_minsize=8, uniformtext_mode="show")
    

    # Co-occurrence bar chart
    def should_exclude_cooccur_bar_row(row):
        primary = str(row["Primary"])
        also_found = str(row["Also Found"])
        if also_found in aggregate_children.get(primary, set()):
            return True
        if also_found == substance_parents.get(primary):
            return True
        return False

    if has_substance_filter and len(substance) == 1:
        # Show detailed co-occurrence for single selected substance
        cooccur_data = build_cooccurrence_data(df)
        selected_substance = substance[0]

        if not cooccur_data.empty and "Primary" in cooccur_data.columns:
            cooccur_filtered = cooccur_data[cooccur_data["Primary"] == selected_substance].copy()
            cooccur_filtered = cooccur_filtered[
                ~cooccur_filtered.apply(should_exclude_cooccur_bar_row, axis=1)
            ]
        else:
            cooccur_filtered = pd.DataFrame()

        print(f"[update_dashboard] cooccur_filtered rows={len(cooccur_filtered)} for substance={selected_substance}")

        if not cooccur_filtered.empty:
            cooccur_filtered = cooccur_filtered.sort_values("Percentage", ascending=True)
            cooccur_filtered["display_pct"] = cooccur_filtered["Percentage"].apply(lambda x: f"{x:.1f}%")

            cooccur_bar = px.bar(
                cooccur_filtered,
                x="Also Found",
                y="Percentage",
                text="display_pct",
                labels={"Percentage": "Co-occurrence %", "Also Found": "Co-occurring Substance"},
            )
            apply_standard_single_series_bar_trace(cooccur_bar)
            apply_standard_bar_layout(cooccur_bar, title=f"Co-occurrence by Selected Substance ({selected_substance})")
        else:
            cooccur_bar = px.bar()
            apply_standard_bar_layout(cooccur_bar, title=f"Co-occurrence by Selected Substance ({selected_substance})")

    elif has_substance_filter:
        # Multiple substances selected - show grouped bar
        cooccur_data = build_cooccurrence_data(df)

        if not cooccur_data.empty and "Primary" in cooccur_data.columns:
            cooccur_filtered = cooccur_data[cooccur_data["Primary"].isin(substance)].copy()
            cooccur_filtered = cooccur_filtered[
                ~cooccur_filtered.apply(should_exclude_cooccur_bar_row, axis=1)
            ]
        else:
            cooccur_filtered = pd.DataFrame()

        if not cooccur_filtered.empty:
            cooccur_bar = px.bar(
                cooccur_filtered,
                x="Also Found",
                y="Percentage",
                color="Primary",
                barmode="group",
                labels={"Percentage": "Co-occurrence %", "Also Found": "Co-occurring Substance", "Primary": "Primary Substance"},
            )
            apply_standard_bar_layout(cooccur_bar, title="Co-occurrence by Selected Substance")
        else:
            cooccur_bar = px.bar()
            apply_standard_bar_layout(cooccur_bar, title="Co-occurrence by Selected Substance")

    else:
        # No substance filter - omit aggregate categories and show grouped bar
        df_no_agg = df[~df["substance"].astype(str).isin(aggregate_substances)]
        cooccur_data = build_cooccurrence_data(df_no_agg)

        if not cooccur_data.empty and "Primary" in cooccur_data.columns:
            cooccur_bar = px.bar(
                cooccur_data,
                x="Also Found",
                y="Percentage",
                color="Primary",
                barmode="group",
                labels={"Percentage": "Co-occurrence %", "Also Found": "Co-occurring Substance", "Primary": "Primary Substance"},
            )
            apply_standard_bar_layout(cooccur_bar, title="Co-occurrence by Selected Substance")
        else:
            cooccur_bar = px.bar()
            apply_standard_bar_layout(cooccur_bar, title="Co-occurrence by Selected Substance")
    
    # Summary tables
    def summary_table(group_col, categories=None, filter_selection=None):
        return build_summary_count_table(
            df,
            group_col=group_col,
            id_col="record_id",
            categories=categories,
            filter_selection=filter_selection,
            include_statewide_county=(group_col == "county" and include_statewide_county_outputs),
            count_label="Records",
        )
        
    return (
        kpi_display,
        substance_bar,
        year_line,
        county_line,
        sunburst_fig,
        cooccur_bar,
        summary_table("county", county_opts, filter_selection=county),
        summary_table("age_group", age_opts, filter_selection=age),
        summary_table("sex", sex_opts, filter_selection=sex),
        summary_table("race_ethnicity", race_ethnicity_opts, filter_selection=race),
        summary_table("hawaii_residency", residency_opts, filter_selection=residency),
        summary_table("year", year_opts, filter_selection=year),
    )

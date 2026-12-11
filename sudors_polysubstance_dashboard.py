# sudors_polysubstance_dashboard.py — Alternative visualizations for substance co-occurrence patterns


import pandas as pd
import dash_bootstrap_components as dbc
from dash import dcc, html, Input, Output, callback
from cache_config import cache
import plotly.express as px
import plotly.graph_objects as go
from theme import register_template
from db_utils import execute_query
import re
from dashboard_utils import (
   apply_year_filter,
   load_sql_query,
   sort_opts,
   opts_list,
   graph_block,
   make_kpi_card,
   make_left_sidebar,
    compute_last_updated_value,
    make_right_summary_tables_col,
    compute_adaptive_horizontal_bar_height,
   make_filters_card,
   dropdown_filter,
   format_count_display,
    build_suppressed_percentage_columns,
    format_display_list,
    wrap_axis_label,
    apply_standard_bar_layout,
    apply_standard_single_series_bar_trace,
    apply_standard_line_layout,
    apply_standard_non_axis_layout,
    build_summary_count_table,
)

register_template()

# ----------------------------
# Data helpers
# ----------------------------

def load_sudors_dataframe_from_db():
   """
   This helper:
     1. Loads the main SQL query by name.
     2. Connects to the database and runs the query.
     3. Cleans up some columns so the rest of the app is easier to write.

   Why: having this in one place avoids repeating the same database
   logic in multiple callbacks.
  
   Note: Uses either SQLite or MSSQL automatically based on config.
   """
   # Grab the SQL for our main data
   sql = load_sql_query("load_sudors_polysubstance_data")
  
   # Execute query using db_utils (automatically uses correct database)
   df = execute_query(sql)
   df['substance'] = df['substance'].str.title()
   print(f"load_sudors_polysubstance_data returned {len(df):,} rows")

    # If there is no data, we stop early instead of showing a broken page
   if df.empty:
       raise RuntimeError("Query returned 0 rows.")

   # Make the year column numeric for sorting, then string for filtering
   if "year" in df.columns:
       df["year"] = pd.to_numeric(df["year"], errors="coerce")
       # Now convert to string for filtering and UI consistency
       df["year"] = df["year"].fillna("Unknown").astype(int).astype(str)

   # For these columns, replace missing values with "Unknown"
   # so we don't get blank labels in filters and tables.
   for col in ["substance", "homeless", "sex", "age_cat", "race_ethnicity", "is_hawaii_resident", "year"]:
       if col in df.columns:
           df[col] = df[col].fillna("Unknown")
   return df

# Load the full dataset once at startup.
# The callbacks will reuse this instead of hitting the database every time.
df_raw = load_sudors_dataframe_from_db()
last_updated_value = compute_last_updated_value(df_raw)

# Total unique incidents for the static KPI card.
total_unique = df_raw["incident_id"].nunique() if "incident_id" in df_raw.columns else 0

# Build the lists of choices for each filter only if the column exists.
substance_opts  = sort_opts(df_raw["substance"])                     if "substance"         in df_raw.columns else []
homeless_opts   = sort_opts(df_raw["homeless"])                      if "homeless"          in df_raw.columns else []
sex_opts        = sort_opts(df_raw["sex"])                           if "sex"               in df_raw.columns else []
age_opts        = sort_opts(df_raw["age_cat"])                       if "age_cat"           in df_raw.columns else []
race_opts       = sort_opts(df_raw["race_ethnicity"])                if "race_ethnicity"    in df_raw.columns else []
year_opts       = sort_opts(df_raw["year"])                          if "year"              in df_raw.columns else []
county_opts     = sort_opts(df_raw["county"])                        if "county"            in df_raw.columns else []
hawaii_residency_opts = sort_opts(df_raw["is_hawaii_resident"])      if "is_hawaii_resident" in df_raw.columns else []
bystander_present_opts = sort_opts(df_raw["bystander_present"])      if "bystander_present" in df_raw.columns else []


# ----------------------------
# Helper Functions
# ----------------------------

def build_cooccurrence_matrix(df):
   """
   Build a co-occurrence matrix showing how often substances appear together.
  
   Returns a DataFrame where rows and columns are substances, and values are
   the count of records where both substances appear together.
   """
   # Create a pivot table: rows=record_id, columns=substance, values=1 if present
   substance_matrix = df.pivot_table(
       index='incident_id',
       columns='substance',
       aggfunc='size',
       fill_value=0
   ).clip(upper=1)  # Convert to binary (0 or 1)
  
   # Calculate co-occurrence: matrix multiplication
   cooccurrence = substance_matrix.T.dot(substance_matrix)
  
   return cooccurrence

def build_correlation_matrix(df):
   """
   Build a correlation matrix showing the correlation between substance occurrences.
   """
   substance_matrix = df.pivot_table(
       index='incident_id',
       columns='substance',
       aggfunc='size',
       fill_value=0
   ).clip(upper=1)
  
   return substance_matrix.corr()

def build_cooccurrence_data(df):
   """
   Build data for grouped bar chart showing co-occurrence percentages.

   For each substance, calculate what % of records also have other substances.
   """
   results = []
  
   for primary_substance in df['substance'].unique():
       # Get all records with this primary substance
       records = df[df['substance'] == primary_substance]['incident_id'].unique()
       total = len(records)
      
       if total == 0:
           continue
      
       # For each other substance, count how many of these records also have it
       for other_substance in df['substance'].unique():
           if other_substance != primary_substance:
               count = df[
                   (df['incident_id'].isin(records)) &
                   (df['substance'] == other_substance)
               ]['incident_id'].nunique()
              
               results.append({
                   'Primary': primary_substance,
                   'Also Found': other_substance,
                   'Percentage': (count / total) * 100,
                   'Count': count,
                   'Total': total
               })
  
   return pd.DataFrame(results)

def build_sunburst_cooccurrence_data(df):
   results = []

   grouped = df.groupby("incident_id")["substance"].unique()

   for substances in grouped:
       for i in range(len(substances)):
           for j in range(len(substances)):
               if i != j:
                   results.append({
                       'Primary': substances[i],
                       'Also Found': substances[j]
                   })

   return pd.DataFrame(results)


def _records_matching_all_selected_substances(frame: pd.DataFrame, selected_values) -> pd.DataFrame:
   """Return rows from incidents that contain ALL selected substances."""
   if not selected_values:
       return frame.copy()

   if not {"incident_id", "substance"}.issubset(frame.columns):
       return frame.iloc[0:0].copy()

   selected = [str(v).strip() for v in selected_values if str(v).strip()]
   if not selected:
       return frame.copy()

   selected_set = set(selected)
   hits = (
       frame[frame["substance"].astype(str).isin(selected_set)][["incident_id", "substance"]]
       .drop_duplicates()
   )
   required_count = len(selected_set)
   incident_match_counts = hits.groupby("incident_id")["substance"].nunique()
   matched_ids = incident_match_counts[incident_match_counts == required_count].index
   return frame[frame["incident_id"].isin(matched_ids)].copy()


# ----------------------------
# UI Components
# ----------------------------

# This link helps keyboard and screen reader users jump straight to the filters.
skip_link = html.A(
  "Skip to filters",
  href="#sudors-cooccurrence-filters",
  className="visually-hidden-focusable",
  tabIndex=0
)

reset_filters_button = dbc.Button(
   "Reset All Filters",
   id="sudors-cooccurrence-reset-filters-btn",
   color="secondary",
   outline=True,
   className="w-100 mb-3",
   n_clicks=0,
)

# Big green card that shows the total number of deaths.
kpi_card = make_kpi_card(
   label="Number of Unintentional or Undetermined Overdose Deaths (Polysubstance)",
   count_id="sudors-cooccurrence-kpi-total",
)

# Card holding all the filter controls down the left side.
# Filter display order is managed centrally in dashboard_utils.make_filters_card.
filters_card = make_filters_card(
   card_id="sudors-cooccurrence-filters",
   title="Filter Data",
   filters=[
       dropdown_filter("Substance", "sudors-cooccurrence-substance-filter", options=opts_list(substance_opts), multi=True, placeholder="All"),
       dropdown_filter("County", "sudors-cooccurrence-county-filter", options=opts_list(county_opts), multi=True, placeholder="All"),
       dropdown_filter("Homeless", "sudors-cooccurrence-homeless-filter", options=opts_list(homeless_opts), multi=True, placeholder="All"),
       dropdown_filter("Race/Ethnicity", "sudors-cooccurrence-race-filter", options=opts_list(race_opts), multi=True, placeholder="All"),
       dropdown_filter("Sex", "sudors-cooccurrence-sex-filter", options=opts_list(sex_opts), multi=True, placeholder="All"),
       dropdown_filter("Age Group", "sudors-cooccurrence-age-filter", options=opts_list(age_opts), multi=True, placeholder="All"),
       dropdown_filter("Calendar Year", "sudors-cooccurrence-year-filter", options=opts_list(year_opts), multi=True, placeholder="All"),
       dropdown_filter("Hawaii Resident", "sudors-cooccurrence-hawaii-residency-filter", options=opts_list(hawaii_residency_opts), multi=True, placeholder="All"),
       dropdown_filter("Bystander Present", "sudors-cooccurrence-bystander-present-filter", options=opts_list(bystander_present_opts), multi=True, placeholder="All"),
   ],
)

from section_texts import SECTION_TEXTS
sudors_cooccurrence_sidebar_text = SECTION_TEXTS.get("sudors-polysubstance", [])

def layout():
    """
    Build the discharges dashboard layout.
    """
    # Adjust plot heights for desktop
    bar_h = f"{compute_adaptive_horizontal_bar_height(len(substance_opts))}px"
    sunburst_h = "820px"

# Left column: updated for nested md=4
    left_col = make_left_sidebar(
        kpi_card,
        reset_filters_button,
        filters_card,
        helper_text=sudors_cooccurrence_sidebar_text,
        #last_updated_value=last_updated_value,
        last_updated_value='Oct. 06, 2026',        
        xs=12,
        md=4, # CHANGED from 3 to 4
    )

    # Center column: updated for nested md=8
    center_col = dbc.Col(
        [
            html.Div(
                dcc.Loading(
                    dcc.Graph(
                        id="sudors-alt-cooccurrence-sunburst",
                        config={"displayModeBar": True, "displaylogo": False},
                        style={"height": sunburst_h},
                    )
                ),
                className="mb-4",
            ),

            html.Div(
                dcc.Loading(
                    dcc.Graph(
                        id="sudors-cooccurrence-bar",
                        config={"displayModeBar": True, "displaylogo": False},
                        style={"width": "100%"},
                    )
                ),
                className="mb-4",
                style={"overflow": "visible"},
            ),
            html.P("Bar chart showing deaths by cooccurring substances.", className="visually-hidden"),

            html.Div(
                dcc.Loading(
                    dcc.Graph(
                        id="sudors-cooccurrence-line-county",
                        config={"displayModeBar": True, "displaylogo": False},
                        style={"height": "400px"},
                    )
                ),
                className="mb-4",
            ),
            html.P("Line chart showing yearly deaths by county.", className="visually-hidden"),

            html.Div(
                dcc.Loading(
                    dcc.Graph(
                        id="sudors-cooccurrence-line-age",
                        config={"displayModeBar": True, "displaylogo": False},
                        style={"height": "400px"},
                    )
                ),
                className="mb-4",
            ),
            html.P("Line chart showing yearly deaths by age group.", className="visually-hidden"),
        ],
        xs=12, md=8 # CHANGED from 6 to 8
    )

    # Center alt column: updated to take full width (md=12) of the nested wrapper
    center_alt_col = dbc.Col([
        # Cooccurrence Chart
        dbc.Row([
            dbc.Col([
                dcc.Loading(
                    dcc.Graph(
                        id="sudors-alt-cooccurrence-bar-chart",
                        config={"displayModeBar": True, "displaylogo": False},
                        style={"height": bar_h},
                    )
                )
            ])
        ])
    ], xs=12, md=12, className="mb-4") # CHANGED from 9 to 12

    # Right column: Remains exactly the same (md=3)
    right_col = make_right_summary_tables_col(
        [
            ("County", "sudors-cooccurrence-table-county"),
            ("Race/Ethnicity", "sudors-cooccurrence-table-race"),
            ("Sex at Birth", "sudors-cooccurrence-table-sex"),
            ("Homeless", "sudors-cooccurrence-table-homeless"),
            ("Hawaii Resident", "sudors-cooccurrence-table-hawaii-residency"),
            ("Calendar Year", "sudors-cooccurrence-table-year"),
            ("Age Group", "sudors-cooccurrence-table-age"),
        ],
        xs=12,
        md=3,
    )

    # RESTRUCTURED RETURN BLOCK
    return dbc.Container([
        skip_link,
        html.Div([
            dbc.Row([
                
                # 1. THE LEFT WRAPPER (Takes up 9 columns on the main grid)
                dbc.Col([
                    # Top inner row (Left and Center)
                    dbc.Row([left_col, center_col], className="g-3"),
                ], xs=12, md=9),

                # 2. THE RIGHT WRAPPER (Takes up 3 columns on the main grid)
                right_col
                
            ], className="g-3"),

            # Full-width grouped co-occurrence chart row
            dbc.Row([center_alt_col], className="g-3 mt-0"),
        ], id="sudors-cooccurrence-section"),
    ], fluid=True, className="p-2")

# This is the default layout used when the app imports this file.
layout = layout()


# ----------------------------
# Callbacks
# ----------------------------

@callback(
   # filters
   Output("sudors-cooccurrence-substance-filter", "value"),
   Output("sudors-cooccurrence-county-filter", "value"),
   Output("sudors-cooccurrence-homeless-filter", "value"),
   Output("sudors-cooccurrence-race-filter", "value"),
   Output("sudors-cooccurrence-sex-filter", "value"),
   Output("sudors-cooccurrence-age-filter", "value"),
   Output("sudors-cooccurrence-year-filter", "value"),
   Output("sudors-cooccurrence-hawaii-residency-filter", "value"),
   Output("sudors-cooccurrence-bystander-present-filter", "value"),
   Input("sudors-cooccurrence-reset-filters-btn", "n_clicks"),
   prevent_initial_call=True,
)
@cache.memoize(timeout=86400)
def reset_cooccurrence_filters(_n_clicks):
   # Reset all multi-select dropdowns to their default empty state.
   return None, None, None, None, None, None, None, None, None

@callback(
   # kpi card
   Output("sudors-cooccurrence-kpi-total", "children"),
   # graphs
   Output("sudors-cooccurrence-bar", "figure"),
    # tables
    Output("sudors-cooccurrence-table-county", "children"),
    Output("sudors-cooccurrence-table-race", "children"),
    Output("sudors-cooccurrence-table-sex", "children"),
    Output("sudors-cooccurrence-table-homeless", "children"),
    Output("sudors-cooccurrence-table-year", "children"),
    Output("sudors-cooccurrence-table-age", "children"),
    Output("sudors-cooccurrence-table-hawaii-residency", "children"),
   # graphs - line charts for county and age
   Output("sudors-cooccurrence-line-county", "figure"),
   Output("sudors-cooccurrence-line-age", "figure"),
   # filters
   Input("sudors-cooccurrence-substance-filter", "value"),
   Input("sudors-cooccurrence-county-filter", "value"),
   Input("sudors-cooccurrence-homeless-filter", "value"),
   Input("sudors-cooccurrence-sex-filter", "value"),
   Input("sudors-cooccurrence-age-filter", "value"),
   Input("sudors-cooccurrence-race-filter", "value"),
   Input("sudors-cooccurrence-year-filter", "value"),
   Input("sudors-cooccurrence-hawaii-residency-filter", "value"),
   Input("sudors-cooccurrence-bystander-present-filter", "value"),
)
@cache.memoize(timeout=86400)
def update_dashboard(substance, county, homeless, sex, age, race, year, hawaii_residency, bystander_present):
   """
   This function runs every time the user changes a filter.
   It updates all the discharge visualizations and tables.
   """

   def apply_filter(frame, col, val):
       """
       Small helper so we don't repeat the same filter logic.

       If the user did not pick anything, we leave the data alone.
       If they picked one or more values, we only keep matching rows.
       """
       if val is None or (isinstance(val, (list, tuple)) and len(val) == 0):
           return frame
       if isinstance(val, (list, tuple)):
           return frame[frame[col].isin(val)]
       return frame[frame[col] == val]


   selected_values = (
       [v for v in substance if v]
       if isinstance(substance, (list, tuple, set))
       else ([substance] if substance else [])
   )

   # Start from the full dataset each time.
   dff_base = df_raw.copy()

   # Apply non-substance filters first.
   if "homeless" in dff_base.columns:       dff_base = apply_filter(dff_base, "homeless", homeless)
   if "county" in dff_base.columns:         dff_base = apply_filter(dff_base, "county", county)
   if "sex" in dff_base.columns:            dff_base = apply_filter(dff_base, "sex", sex)
   if "age_cat" in dff_base.columns:        dff_base = apply_filter(dff_base, "age_cat", age)
   if "race_ethnicity" in dff_base.columns: dff_base = apply_filter(dff_base, "race_ethnicity", race)
   if "year" in dff_base.columns:           dff_base = apply_year_filter(dff_base, "year", year)
   if "is_hawaii_resident" in dff_base.columns: dff_base = apply_filter(dff_base, "is_hawaii_resident", hawaii_residency)
   if "bystander_present" in dff_base.columns: dff_base = apply_filter(dff_base, "bystander_present", bystander_present)

   dff = dff_base.copy()
   if selected_values and {"incident_id", "substance"}.issubset(dff_base.columns):
       dff = _records_matching_all_selected_substances(dff_base, selected_values)

   # Count unique discharges (each record_id represents one discharge).
   # Used to update the total on the KPI card when user selects the filter
   filter_total = dff["incident_id"].nunique()

   # ---------- Helper for the summary tables ----------
   # Use shared build_summary_count_table for summary tables
   def summary_table(group_col, categories=None, filter_selection=None):
        return build_summary_count_table(
            dff,
            group_col=group_col,
            id_col="incident_id",
            categories=categories,
            filter_selection=filter_selection,
            count_label="Deaths",
        )
   table_race = summary_table("race_ethnicity", categories=race_opts, filter_selection=race)
   table_sex = summary_table("sex", categories=sex_opts, filter_selection=sex)
   table_county = summary_table("county", categories=county_opts, filter_selection=county)
   table_homeless = summary_table("homeless", categories=homeless_opts, filter_selection=homeless)
   table_year = summary_table("year", categories=year_opts, filter_selection=year)
   table_age = summary_table("age_cat", categories=age_opts, filter_selection=age)
   table_hawaii_residency = summary_table("is_hawaii_resident", categories=hawaii_residency_opts, filter_selection=hawaii_residency)

   # ---------- Bar chart: Deaths by Substance ----------
   if {"substance"}.issubset(dff.columns):
       bar_source = dff.copy()
       if selected_values:
           selected_set = {str(v) for v in selected_values}
           bar_source = bar_source[~bar_source["substance"].astype(str).isin(selected_set)]

       by_sub = (
           bar_source.groupby("substance")["incident_id"].nunique()
           .reset_index(name="count")
           .sort_values("count", ascending=True)
       )

       if by_sub.empty:
           sud_bar = go.Figure().add_annotation(
               text="No additional co-substances found with selected substance(s)",
               showarrow=False,
           )
           apply_standard_bar_layout(
                sud_bar,
                xaxis=dict(rangemode="tozero"),
                title="SUDORS Deaths by Co-occurring Substances",
            )
           empty_line = px.line()
           return (
               format_count_display(filter_total),
               sud_bar,
               table_county,
               table_race,
               table_sex,
               table_homeless,
               table_year,
               table_age,
               table_hawaii_residency,
               empty_line,
               empty_line,
           )

       def ellipsize(text, max_len=25):
           if text is None:
               return text
           return text if len(text) <= max_len else text[:max_len] + "..."

       # Cuts off label length after 25 characters
       by_sub["substance_label"] = by_sub["substance"].apply(ellipsize)
       by_sub["display_count"] = by_sub["count"].apply(format_count_display)

       sud_bar = px.bar(
           by_sub,
          x="count",
           y="substance_label",
           barmode="stack",
           text="display_count",
          labels={"count": "Number of Deaths", "substance_label": "Cause of Death<br>(Not Mutually Exclusive)"},
       )

       apply_standard_single_series_bar_trace(sud_bar)
       sud_bar.update_traces(hovertemplate="%{y}: %{text}<extra></extra>")

       apply_standard_bar_layout(
           sud_bar,
           xaxis=dict(rangemode="tozero"),
           title="SUDORS Deaths by Co-occurring Substances",
       )
   else:
       sud_bar = px.bar()
       apply_standard_bar_layout(
           sud_bar,
           xaxis=dict(rangemode="tozero"),
           title="SUDORS Deaths by Co-occurring Substances",
       )

   # ---------- Line chart: Deaths by County Over Time ----------
   if {"year", "county"}.issubset(dff.columns):
       by_year_county = (
           dff.groupby(["year", "county"])["incident_id"].nunique()
           .reset_index(name="count")
           .sort_values(["year", "county"])
       )

       line_county = px.line(
           by_year_county,
           x="year",
           y="count",
           color="county",
           markers=True,
           labels={"year": "Year", "count": "Number of Deaths", "county": "County"},
       )
       by_year_county["display_count"] = by_year_county["count"].apply(format_count_display)

       for trace in line_county.data:
           county_name = trace.name
           county_df = by_year_county[by_year_county["county"] == county_name]
           county_df = county_df.sort_values("year")
           trace.customdata = county_df[["display_count"]]
           trace.hovertemplate = "Year: %{x}<br>County: %{fullData.name}<br>Deaths: %{customdata[0]}<extra></extra>"

       apply_standard_line_layout(line_county)
       line_county.update_layout(title="Yearly Deaths by County")
   else:
       line_county = px.line()
       line_county.update_layout(title="Yearly Deaths by County")

   # ---------- Line chart: Deaths by Age Group Over Time ----------
   if {"year", "age_cat"}.issubset(dff.columns):
       by_year_age = (
           dff.groupby(["year", "age_cat"])["incident_id"].nunique()
           .reset_index(name="count")
           .sort_values(["year", "age_cat"])
       )

       line_age = px.line(
           by_year_age,
           x="year",
           y="count",
           color="age_cat",
           markers=True,
           labels={"year": "Year", "count": "Number of Deaths", "age_cat": "Age Group"},
       )
       by_year_age["display_count"] = by_year_age["count"].apply(format_count_display)

       for trace in line_age.data:
           age_name = trace.name
           age_df = by_year_age[by_year_age["age_cat"] == age_name]
           age_df = age_df.sort_values("year")
           trace.customdata = age_df[["display_count"]]
           trace.hovertemplate = "Year: %{x}<br>Age Group: %{fullData.name}<br>Deaths: %{customdata[0]}<extra></extra>"

       apply_standard_line_layout(line_age)
       line_age.update_layout(title="Yearly Deaths by Age Group")
   else:
       line_age = px.line()
       line_age.update_layout(title="Yearly Deaths by Age Group")

   # Return all the updated visuals and tables to Dash
   return (
       format_count_display(filter_total),
       sud_bar,
       table_county,
       table_race,
       table_sex,
       table_homeless,
       table_year,
       table_age,
       table_hawaii_residency,
       line_county,
       line_age,
   )

@callback(
    Output("sudors-alt-cooccurrence-bar-chart", "figure"),
    Output("sudors-alt-cooccurrence-sunburst", "figure"),
    # filters
    Input("sudors-cooccurrence-substance-filter", "value"),
    Input("sudors-cooccurrence-homeless-filter", "value"),
    Input("sudors-cooccurrence-sex-filter", "value"),
    Input("sudors-cooccurrence-age-filter", "value"),
    Input("sudors-cooccurrence-race-filter", "value"),
    Input("sudors-cooccurrence-year-filter", "value"),
)
@cache.memoize(timeout=86400)
def update_alternative_charts(substance, homeless, sex, age, race, year):

    def apply_filter(frame, col, val):
        """
        Small helper so we don't repeat the same filter logic.

        If the user did not pick anything, we leave the data alone.
        If they picked one or more values, we only keep matching rows.
        """
        if val is None or (isinstance(val, (list, tuple)) and len(val) == 0):
            return frame
        if isinstance(val, (list, tuple)):
            return frame[frame[col].isin(val)]
        return frame[frame[col] == val]

    selected_values = (
        [v for v in substance if v]
        if isinstance(substance, (list, tuple, set))
        else ([substance] if substance else [])
    )

    # Start from the full dataset each time.
    dff = df_raw.copy()

    # Apply non-substance filters first.
    if "homeless" in dff.columns:       dff = apply_filter(dff, "homeless", homeless)
    if "sex" in dff.columns:            dff = apply_filter(dff, "sex", sex)
    if "age_cat" in dff.columns:        dff = apply_filter(dff, "age_cat", age)
    if "race_ethnicity" in dff.columns: dff = apply_filter(dff, "race_ethnicity", race)
    if "year" in dff.columns:           dff = apply_year_filter(dff, "year", year)

    if selected_values and {"incident_id", "substance"}.issubset(dff.columns):
        dff = _records_matching_all_selected_substances(dff, selected_values)

    if dff.empty:
        empty_fig = go.Figure().add_annotation(text="No data matching filters", showarrow=False)
        # return both the bar and sunburst figures
        return empty_fig, empty_fig
    
    # --- Bar Chart ---
    aggregate_children = {
        "All Opioids": {"Fentanyl", "Heroin", "Prescription Opioids", "Other Opioids"},
        "All Stimulants": {"Methamphetamine", "Cocaine", "Other Stimulants"},
    }
    aggregate_substances = set(aggregate_children.keys())
    substance_parents = {
        child: parent
        for parent, children in aggregate_children.items()
        for child in children
    }

    if selected_values:
        selected_set = {str(v) for v in selected_values}
        excluded_bar = set(selected_set)
        for selected in selected_set:
            # If an aggregate is selected, omit its member substances
            excluded_bar |= aggregate_children.get(selected, set())
            # If a member substance is selected, omit its parent aggregate
            if selected in substance_parents:
                excluded_bar.add(substance_parents[selected])

        total_records = dff["incident_id"].nunique()
        co_data = (
            dff.groupby("substance")["incident_id"]
            .nunique()
            .reset_index(name="Count")
        )
        co_data = co_data[~co_data["substance"].astype(str).isin(excluded_bar)]

        if co_data.empty:
            bar_fig = go.Figure().add_annotation(
                text="No additional co-substances found with selected substance(s)",
                showarrow=False,
            )
        else:
            co_data = co_data.rename(columns={"substance": "Also Found"})
            co_data["Total"] = total_records
            co_data["Percentage"] = (co_data["Count"] / total_records) * 100
            co_data = co_data.sort_values("Percentage", ascending=False)
            co_data["Count_formatted"] = co_data["Count"].apply(format_count_display)
            co_data["Total_formatted"] = co_data["Total"].apply(format_count_display)
            co_data["Plot_Percentage"], co_data["Percentage_display"], _ = build_suppressed_percentage_columns(
                co_data["Percentage"],
                count_display_values=co_data["Count_formatted"],
                decimals=1,
            )
            co_data["Cooccurrence_line"] = co_data["Percentage_display"].apply(
                lambda pct: (
                    f"Co-occurrence: {pct}"
                    if pd.notna(pct) and str(pct).strip()
                    else "Co-occurrence: Suppressed"
                )
            )
            co_data["label"] = co_data.apply(
                lambda row: (
                    f"{row['Percentage_display']} (n={row['Count_formatted']})"
                    if pd.notna(row["Percentage_display"]) and str(row["Percentage_display"]).strip()
                    else row["Count_formatted"]
                ),
                axis=1,
            )

            bar_fig = px.bar(
                co_data,
                x="Plot_Percentage",
                y="Also Found",
                orientation="h",
                labels={"Plot_Percentage": "Co-occurrence %", "Also Found": "Co-occurring Substances"},
                text="label",
                custom_data=["Count_formatted", "Total_formatted", "Cooccurrence_line"],
            )
            apply_standard_single_series_bar_trace(
                bar_fig,
                cliponaxis=True,
                hovertemplate="<b>%{y}</b><br>"
                             "%{customdata[2]}<br>"
                             "Count: %{customdata[0]}<br>"
                             "Total: %{customdata[1]}<extra></extra>",
            )
            max_pct = float(co_data["Plot_Percentage"].max()) if not co_data.empty else 0.0
            bar_fig.update_xaxes(range=[0, max_pct * 1.15 if max_pct else 1])
            bar_fig.update_yaxes(
                categoryorder="array",
                categoryarray=co_data["Also Found"].tolist()[::-1],
            )
            apply_standard_bar_layout(bar_fig, title="SUDORS Co-occurrence Rate with Selected Substance")

    else:
        dff_no_agg = dff[~dff["substance"].astype(str).isin(aggregate_substances)]
        co_data = build_cooccurrence_data(dff_no_agg)
        if co_data.empty:
            bar_fig = go.Figure().add_annotation(text="No co-occurrence data", showarrow=False)
        else:
            co_data['Count_formatted'] = co_data['Count'].apply(format_count_display)
            co_data['Total_formatted'] = co_data['Total'].apply(format_count_display)
            co_data['Plot_Percentage'], co_data['Percentage_display'], _ = build_suppressed_percentage_columns(
                co_data['Percentage'],
                count_display_values=co_data['Count_formatted'],
                decimals=1,
            )
            co_data['Cooccurrence_line'] = co_data['Percentage_display'].apply(
                lambda pct: (
                    f"Co-occurrence: {pct}"
                    if pd.notna(pct) and str(pct).strip()
                    else "Co-occurrence: Suppressed"
                )
            )

            bar_fig = px.bar(
                co_data,
                x='Primary',
                y='Plot_Percentage',
                color='Also Found',
                barmode='group',
                labels={'Plot_Percentage': 'Co-occurrence %', 'Primary': 'Primary Substance'},
                text=co_data['Percentage_display'],
                custom_data=['Count_formatted', 'Total_formatted', 'Cooccurrence_line', 'Also Found']
            )
            bar_fig.update_traces(
                textposition='inside',
                hovertemplate='<b>%{customdata[3]}</b><br>' +
                            'Primary: %{x}<br>' +
                            '%{customdata[2]}<br>' +
                            'Count: %{customdata[0]}<br>' +
                            'Total: %{customdata[1]}<extra></extra>',
            )
            bar_fig.update_layout(legend=dict(orientation="v", x=1.02, y=1, xanchor="left", yanchor="top"))
            apply_standard_bar_layout(bar_fig, title="SUDORS Co-occurrence Rate with Selected Substance")

    # --- Sunburst Chart ---
    def format_sunburst_count(val: int, suppress: bool = True) -> str:
        count = int(val)
        if suppress and count < 10:
            return "<10*"
        return f"{count:,}"

    if selected_values:
        selected_label = selected_values[0] if len(selected_values) == 1 else format_display_list(selected_values)
        selected_label_wrapped = wrap_axis_label(selected_label, max_len=28)
        selected_set = {str(v) for v in selected_values}

        excluded_outer = set(selected_set) | aggregate_substances
        for selected in selected_set:
            excluded_outer |= aggregate_children.get(selected, set())

        cohort_records = dff.drop_duplicates(subset=["incident_id", "substance"])
        outer_counts = (
            cohort_records.groupby("substance")["incident_id"]
            .nunique()
            .sort_values(ascending=False)
        )
        outer_counts = outer_counts[~outer_counts.index.astype(str).isin(excluded_outer)]

        if outer_counts.empty:
            sun_fig = go.Figure().add_annotation(text="No co-occurrence data available", showarrow=False)
        else:
            root_value = float(outer_counts.sum())
            root_unique = int(dff["incident_id"].nunique())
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

            sun_fig = go.Figure(go.Sunburst(
                ids=ids,
                labels=labels,
                parents=parents,
                values=values,
                customdata=customdata,
                branchvalues="total",
                insidetextorientation="horizontal",
                hovertemplate=(
                    "<b>%{customdata[2]}</b><br>"
                    "Raw Count: %{customdata[0]}<br>"
                    "Cohort: %{customdata[1]}<extra></extra>"
                ),
            ))
            apply_standard_non_axis_layout(sun_fig, title="SUDORS Substance Co-occurrence")
            sun_fig.update_layout(uniformtext_minsize=8, uniformtext_mode="show")
    else:
        sunburst_data = build_sunburst_cooccurrence_data(dff)
        if sunburst_data.empty:
            sun_fig = go.Figure().add_annotation(text="No co-occurrence data available", showarrow=False)
        else:
            sunburst_counts = sunburst_data.value_counts().reset_index(name="Count")

            def should_exclude_outer(row):
                primary = str(row["Primary"])
                also_found = str(row["Also Found"])
                if also_found in aggregate_substances:
                    return True
                return also_found in aggregate_children.get(primary, set())

            sunburst_counts = sunburst_counts[
                ~sunburst_counts.apply(should_exclude_outer, axis=1)
            ]

            if sunburst_counts.empty:
                sun_fig = go.Figure().add_annotation(text="No co-occurrence data available", showarrow=False)
            else:
                sun_fig = px.sunburst(
                    sunburst_counts,
                    path=["Primary", "Also Found"],
                    values="Count",
                )
                unique_by_substance = (
                    dff.groupby("substance")["incident_id"].nunique().to_dict()
                )
                trace = sun_fig.data[0]
                hover_counts = [
                    [
                        format_sunburst_count(
                            unique_by_substance.get(label, val) if parent == "" else val,
                            suppress=(parent != ""),
                        )
                    ]
                    for label, parent, val in zip(trace.labels, trace.parents, trace.values)
                ]
                sun_fig.update_traces(
                    customdata=hover_counts,
                    hovertemplate="<b>%{label}</b><br>Count: %{customdata[0]}<extra></extra>",
                )
                apply_standard_non_axis_layout(sun_fig, title="SUDORS Substance Co-occurrence")
                sun_fig.update_layout(uniformtext_minsize=8, uniformtext_mode="show")

    return bar_fig, sun_fig

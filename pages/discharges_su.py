from dash import register_page

import discharges_su_dashboard

register_page(
    __name__,
    path="/discharges-su",
    name="Discharges Related to Substance Use Disorders",
    title="Discharges Related to Substance Use Disorders",
)

layout = discharges_su_dashboard.layout()

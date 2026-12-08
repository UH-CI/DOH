from dash import register_page

import discharges_cooccurring_dashboard as su_co_dash

register_page(
    __name__,
    path="/discharges-cooccurring-su",
    name="Related to Co-Occurring Substance Use and Mental Health Disorders",
    title="Related to Co-Occurring Substance Use and Mental Health Disorders",
)

layout = su_co_dash.layout()

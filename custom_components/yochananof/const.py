"""Constants for the Yochananof integration."""

from datetime import timedelta

DOMAIN = "yochananof"

GRAPHQL_URL = "https://api.yochananof.co.il/graphql"

CONF_PHONE = "phone"
CONF_TOKEN = "token"
CONF_TOKEN_TYPE = "token_type"

TOKEN_TYPE_LOYALTY = "loyalty"
TOKEN_TYPE_CUSTOMER = "customer"

DEFAULT_SCAN_INTERVAL = timedelta(minutes=5)

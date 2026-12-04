"""Where we sell, and how the shop looks in each country.

The UK shop is the original. Customers in France, Germany and Italy see the
same shop in their own language, in euros, with EU shoe sizes.

This file holds the rules. The words for each language live in translations/,
one file per language. The English text is the key in each file.
"""

import json
import math
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Country:
    code: str         # GB, FR, DE or IT
    switch: str       # what the country switch at the top of the page shows
    name: str         # the country's name in its own language
    lang: str         # the language of the pages
    currency: str     # GBP or EUR
    vat_percent: int  # the VAT already included in our prices


COUNTRIES = {
    "GB": Country("GB", "UK", "United Kingdom", "en-GB", "GBP", 20),
    "FR": Country("FR", "FR", "France", "fr", "EUR", 20),
    "DE": Country("DE", "DE", "Deutschland", "de", "EUR", 19),
    "IT": Country("IT", "IT", "Italia", "it", "EUR", 22),
}
UK = COUNTRIES["GB"]


# --- prices -----------------------------------------------------------------

def euro_price(price_pence):
    """Our euro price, in cents, for a UK price in pence.

    £1 is €1.15 on our price list, and we round up to the next €5.
    So £120.00 (12000 pence) becomes €140.00 (14000 cents).
    """
    cents = price_pence * 115 / 100       # pounds to euros at 1.15
    return math.ceil(cents / 500) * 500   # up to the next €5


def local_price(price_pence, country):
    """What one pair costs in this country, in pence or euro cents."""
    return price_pence if country.currency == "GBP" else euro_price(price_pence)


SYMBOLS = {"GBP": "£", "EUR": "€"}


def format_money(amount, currency, lang):
    """Show an amount (in pence or cents) the way people write it in that language.

    English: £1,234.56   French: 1 234,56 €   German and Italian: 1.234,56 €
    """
    whole, cents = divmod(amount, 100)
    symbol = SYMBOLS[currency]
    if lang == "en-GB":
        return f"{symbol}{whole:,}.{cents:02d}"
    thousands = "\u202f" if lang == "fr" else "."   # French uses a narrow space
    return f"{whole:,}".replace(",", thousands) + f",{cents:02d}\u00a0{symbol}"


# --- sizes ------------------------------------------------------------------

# The EU size for each UK size, brand by brand, from each brand's men's size chart.
# The same UK size can be a different EU size at another brand.
EU_SIZES = {
    "Nike": {6: "40", 6.5: "40,5", 7: "41", 7.5: "42", 8: "42,5", 8.5: "43", 9: "44",
             9.5: "44,5", 10: "45", 10.5: "45,5", 11: "46", 11.5: "47", 12: "47,5"},
    "Adidas": {6: "39\u00a0⅓", 6.5: "40", 7: "40\u00a0⅔", 7.5: "41\u00a0⅓", 8: "42", 8.5: "42\u00a0⅔",
               9: "43\u00a0⅓", 9.5: "44", 10: "44\u00a0⅔", 10.5: "45\u00a0⅓", 11: "46",
               11.5: "46\u00a0⅔", 12: "47\u00a0⅓"},
    "New Balance": {6: "39,5", 6.5: "40", 7: "40,5", 7.5: "41,5", 8: "42", 8.5: "42,5", 9: "43",
                    9.5: "44", 10: "44,5", 10.5: "45", 11: "45,5", 11.5: "46,5", 12: "47"},
    "Asics": {6: "40", 6.5: "40,5", 7: "41,5", 7.5: "42", 8: "42,5", 8.5: "43,5", 9: "44",
              9.5: "44,5", 10: "45", 10.5: "46", 11: "46,5", 11.5: "47", 12: "48"},
}


def shoe_size(brand, uk_size, country):
    """'UK 8' in the UK shop. 'EU 42,5 (UK 8)' in France, Germany and Italy.

    The EU label uses non-breaking spaces, so a narrow box can only wrap it
    before the bracket, never between "EU" or "UK" and the number.
    """
    uk = f"{uk_size:g}"
    if country.code == "GB":
        return f"UK {uk}"
    return f"EU\u00a0{EU_SIZES[brand][uk_size]} (UK\u00a0{uk.replace('.', ',')})"


# --- words ------------------------------------------------------------------

TRANSLATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "translations")


def load_catalogue(lang):
    with open(os.path.join(TRANSLATIONS, f"{lang}.json"), encoding="utf-8") as file:
        return json.load(file)


CATALOGUES = {c.lang: load_catalogue(c.lang) for c in COUNTRIES.values() if c is not UK}


def translate(text, country, **values):
    """The words for this country's language, with any {values} filled in.

    The English text is the key. A missing translation is an error: the tests
    check that every language has every piece of text.
    """
    if country.lang != "en-GB":
        text = CATALOGUES[country.lang][text]
    return text.format(**values)

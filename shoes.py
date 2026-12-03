"""How each pair looks on the website.

This file is for display only. Nothing here changes prices, stock or orders.

Every listing gets a drawing of a trainer (see templates/_shoe.html).
We pick the outline from the model and the colours from the colourway.
"""

# The outline we draw for each model. Anything not listed is a low-top.
SILHOUETTES = {
    "Air Jordan 1 Mid": "high",
    "Blazer Mid '77": "high",
    "Air Max 90": "runner",
    "Air Max 1": "runner",
    "Ultraboost 1.0": "runner",
    "2002R": "runner",
    "990v6": "runner",
    "9060": "runner",
    "530": "runner",
    "Gel-Kayano 14": "runner",
    "Gel-1130": "runner",
    "Gel-NYC": "runner",
    "GT-2160": "runner",
}

# Models with a see-through air bubble in the heel.
AIR_WINDOW = {"Air Max 90", "Air Max 1"}

# The colours of each colourway. Parts that are not listed use the defaults below.
#   base: the main upper    overlay: the extra panels    sole / outsole: the bottom
COLOURWAYS = {
    "Triple White": {"base": "#f6f4ef", "overlay": "#e7e4dc", "outsole": "#dcd8ce"},
    "Anniversary Red": {"base": "#f3f0ea", "overlay": "#c62a2f", "toe": "#bdb9b0", "outsole": "#c62a2f"},
    "White on White": {"base": "#f7f5f0", "overlay": "#ece9e1", "outsole": "#e2ded5"},
    "Panda": {"base": "#f6f4ef", "overlay": "#1f1e1b", "outsole": "#1f1e1b"},
    "Grey Fog": {"base": "#f6f4ef", "overlay": "#b6babc", "outsole": "#9fa4a7"},
    "Chicago Black Toe": {"base": "#f6f4ef", "overlay": "#c4232b", "toe": "#1f1e1b",
                          "flash": "#1f1e1b", "collar": "#1f1e1b", "outsole": "#c4232b"},
    "Vintage White": {"base": "#f1ead8", "overlay": "#e9e0c9", "flash": "#1f1e1b",
                      "sole": "#eadcb9", "outsole": "#d9c79c"},
    "Cloud White": {"base": "#f6f4ef", "overlay": "#c9c5bc", "flash": "#1f1e1b",
                    "sole": "#c58c4f", "outsole": "#a26a35"},
    "Collegiate Green": {"base": "#1f5d3d", "overlay": "#1a5034", "flash": "#f2eee3",
                         "laces": "#f2eee3", "sole": "#c58c4f", "outsole": "#a26a35"},
    "Core Black": {"base": "#262522", "overlay": "#33322f", "flash": "#f2f0ea", "laces": "#262522"},
    "Blue Thread": {"base": "#f6f4ef", "overlay": "#2c55c9", "outsole": "#2c55c9"},
    "Green Heel": {"base": "#f7f6f1", "overlay": "#eeece5", "heel": "#1f6b45", "flash": "#e2dfd6"},
    "White Green": {"base": "#f6f4ef", "overlay": "#2f6b4a", "outsole": "#2f6b4a"},
    "Protection Pack Rain Cloud": {"base": "#a8aaa7", "overlay": "#8a8d8a", "flash": "#d8d9d6",
                                   "sole": "#e7e3d9", "outsole": "#7f827f"},
    "Grey": {"base": "#9c9e9d", "overlay": "#7c7f7e", "flash": "#e9e8e4", "sole": "#ebe9e4"},
    "Sea Salt": {"base": "#eee8da", "overlay": "#d6cbb5", "flash": "#bfae8f", "sole": "#f3efe5",
                 "outsole": "#c9bb9f"},
    "Silver Navy": {"base": "#e4e5e8", "overlay": "#b9bdc6", "flash": "#25314f", "outsole": "#25314f"},
    "Cream Pure Silver": {"base": "#efe9da", "overlay": "#c3c5c9", "flash": "#a3a6ab", "sole": "#f3efe4"},
    "White Clay Canyon": {"base": "#f4f1eb", "overlay": "#b58a68", "flash": "#8f6648"},
    "Graphite Grey": {"base": "#8d9094", "overlay": "#5c5f64", "flash": "#c9cbcd", "sole": "#e8e7e3"},
    "Oyster Grey": {"base": "#dcd8cf", "overlay": "#a7a39a", "flash": "#7d796f", "sole": "#eeebe4"},
    "Colne Blue (Limited)": {"base": "#f6f4ef", "overlay": "#2440ff", "outsole": "#2440ff"},
}

DEFAULT_COLOURS = {
    "base": "#ece9e2",
    "overlay": "#c9c5bc",
    "sole": "#f6f4ef",
    "outsole": "#2b2a27",
    "laces": "#f6f4ef",
}

# What we call each condition in the shop, and what it means.
CONDITIONS = {
    "New": ("Deadstock", "Brand new and never worn, in the original box."),
    "Like new": ("Worn once", "Tried on or worn once indoors. No creasing on the toe."),
    "Used": ("Pre-owned", "Worn and cleaned by our team. Light signs of wear."),
}


def shoe_look(product):
    """The outline and colours for one listing's drawing."""
    look = dict(DEFAULT_COLOURS)
    look.update(COLOURWAYS.get(product["colourway"], {}))
    for part in ("toe", "heel", "flash", "eyestay"):
        look.setdefault(part, look["overlay"])
    look.setdefault("collar", look["heel"])
    look["shape"] = SILHOUETTES.get(product["model"], "low")
    look["air"] = product["model"] in AIR_WINDOW
    return look


def condition_label(condition):
    return CONDITIONS.get(condition, (condition, ""))[0]


def condition_note(condition):
    return CONDITIONS.get(condition, (condition, ""))[1]

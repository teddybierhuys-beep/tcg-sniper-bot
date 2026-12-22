"""The words the product search understands, besides the words in the catalogue itself.

Plain lists on purpose: add a word here and the search knows it. Everything is written in lower
case without accents. A product or set can also be found by the words in the set's description
and in someone's own notes, so new sets don't need a change here to be findable by name.
"""

# ---------- product types ----------
TYPE_LABELS = {
    "booster_box": "Booster box", "etb": "Elite Trainer Box", "bundle": "Booster bundle", "pack": "Booster pack",
    "collection": "Collection box", "tin": "Tin", "blister": "Blister", "deck": "Deck",
}
# The app's own product types (ProductCategory.name in lower case)
CATEGORY_TYPES = {
    "booster box": "booster_box", "elite trainer box": "etb", "booster bundle": "bundle", "booster pack": "pack",
    "collection box": "collection", "special collection": "collection", "tin": "tin",
}
# What a type is called, in a product name as well as in a question. Leave out words that tell two
# products of the same type apart ("mini", "premium", "poster"): those are searched as words.
TYPE_NAMES = {
    "booster_box": ["booster box", "boosterbox", "booster display", "boosterdisplay", "display", "display box",
                    "booster doos", "boosterdoos"],
    "etb": ["elite trainer box", "elite trainer", "trainer box", "trainerbox", "etb", "top trainer box", "ttb",
            "elite trainer doos", "trainer doos"],
    "bundle": ["booster bundle", "boosterbundle", "booster bundel", "boosterbundel", "bundle", "bundel"],
    "pack": ["booster pack", "boosterpack", "booster packs", "boosterpacks", "boosterpakje", "boosterpakjes",
             "boosterpakket", "booster pakje", "booster pakjes", "sleeved booster", "losse booster", "single booster"],
    "collection": ["collection box", "collectie box", "collectiebox", "verzamelbox", "verzameldoos", "ex box", "v box",
                   "kollektion", "collection", "collectie"],
    "tin": ["tin", "tins", "blik", "blikje", "blikken", "tinnen doos", "metalen doos",
            "metalen doosje", "blechdose", "tin box", "tinbox"],
    "blister": ["blister", "blisters", "3 pack", "three pack", "tripack", "checklane"],
    "deck": ["deck", "battle deck", "starter deck", "speeldeck", "startersdeck", "speelklaar", "league battle deck"],
}
# How people describe a type (only used for questions; a vague word may mean several types)
TYPE_DESCRIPTIONS = [
    (("booster_box",), ["36 pakjes", "36 boosters", "36 packs", "36 booster packs", "36 packungen", "30 pakjes", "30 packs",
                        "hele doos", "volle doos", "full box", "grote doos boosters", "doos boosters", "doos met boosters",
                        "doos met pakjes", "box of boosters", "box of packs"]),
    (("etb",), ["8 pakjes", "9 pakjes", "8 boosters", "9 boosters", "8 packs", "9 packs", "dobbelstenen", "dobbelsteen",
                "dice", "sleeves", "hoesjes", "wurfel", "energiekaarten"]),
    (("bundle",), ["6 pakjes", "6 boosters", "6 packs", "zes pakjes", "zes boosters", "six packs"]),
    (("pack",), ["1 pakje", "een pakje", "los pakje", "losse pakjes", "losse pakje", "single pack", "loose pack", "pakje",
                 "pakjes", "zakje", "zakjes", "pack", "packs", "packung"]),
    (("collection",), ["cadeauset", "cadeaudoos", "geschenkset", "giftbox", "gift box", "gift set"]),
    (("blister",), ["3 pakjes", "drie pakjes", "3 boosters", "3 packs"]),
    (("booster_box", "etb", "bundle", "collection"), ["doos", "doosje", "grote doos", "big box", "box", "boxje", "schachtel", "karton"]),
    (("booster_box", "bundle", "pack"), ["booster", "boosters"]),
]

# ---------- languages (of the cards) ----------
LANGUAGES = {
    "JP": ["japans", "japanse", "japanese", "japanisch", "japanische", "japan"],
    "EN": ["engels", "engelse", "english", "englisch", "englische"],
    "NL": ["nederlands", "nederlandse", "dutch"],
    "DE": ["duits", "duitse", "german", "deutsch", "deutsche"],
    "FR": ["frans", "franse", "french", "franzosisch"],
    "IT": ["italiaans", "italiaanse", "italian"],
    "ES": ["spaans", "spaanse", "spanish"],
    "KR": ["koreaans", "koreaanse", "korean", "koreanisch"],
    "CN": ["chinees", "chinese", "chinesisch"],
}

# ---------- sets: official English name -> other names people use ----------
SETS = {
    "Prismatic Evolutions": ["prismatic", "prismatic evolution", "prismatische evoluties", "prismatische evolutie",
                             "prismatische entwicklungen", "eevee set", "evoli set", "eeveelutions", "eeveelution"],
    "Surging Sparks": ["surging", "sturmische funken", "pikachu set"],
    "Obsidian Flames": ["obsidian", "obsidianflammen"],
    "Paldean Fates": ["paldean fate", "paldeas schicksale"],
    "Paldea Evolved": ["entwicklungen in paldea"],
    "Paradox Rift": ["paradoxrift"],
    "Temporal Forces": ["gewalten der zeit"],
    "Twilight Masquerade": ["maskerade im zwielicht"],
    "Shrouded Fable": ["nebel der sagen"],
    "Stellar Crown": ["stellarkrone"],
    "Journey Together": ["reisegefahrten"],
    "Destined Rivals": ["ewige rivalen", "team rocket set"],
    "Black Bolt": ["schwarze blitze"],
    "White Flare": ["weisse flammen"],
    "Mega Evolution": ["mega entwicklung", "mega evolutie"],
    "Phantasmal Flames": ["fatale flammen"],
    "Crown Zenith": ["zenit der konige"],
    "Silver Tempest": ["silberne sturmwinde"],
    "Lost Origin": ["verlorener ursprung"],
    "Astral Radiance": ["astralglanz"],
    "Brilliant Stars": ["strahlende sterne"],
    "Fusion Strike": ["fusionsangriff"],
    "Evolving Skies": ["drachenwandel"],
    "Chilling Reign": ["schaurige herrschaft"],
    "Battle Styles": ["kampfstile"],
    "Shining Fates": ["glanzendes schicksal"],
    "Hidden Fates": ["verborgenes schicksal"],
    "Vivid Voltage": ["farbenschock"],
    "Celebrations": ["25 jaar", "25 years", "25th anniversary", "25 jarig jubileum"],
    "151": ["kanto", "eerste generatie", "first generation", "generatie 1", "original 151", "oude pokemon set"],
}

# ---------- Pokémon: name -> (other names and descriptions, sets it is known from) ----------
CHARACTERS = {
    "Charizard": (["glurak", "dracaufeu", "vuurdraak", "oranje draak", "draak met vuur", "fire dragon", "orange dragon",
                   "feuerdrache", "sjarizard", "vuur draak"],
                  ["Obsidian Flames", "151", "Phantasmal Flames", "Paldean Fates"]),
    "Pikachu": (["gele muis", "geel muisje", "gele muisje", "elektrische muis", "yellow mouse", "electric mouse", "gelbe maus"],
                ["Surging Sparks", "Celebrations"]),
    "Eevee": (["evoli", "bruin vosje", "bruine vos", "vosje", "brown fox"], ["Prismatic Evolutions", "Evolving Skies"]),
    "Umbreon": (["nachtara", "noctali", "zwarte vos", "black fox"], ["Prismatic Evolutions", "Evolving Skies"]),
    "Sylveon": (["feelinara", "nymphali", "roze vos", "pink fox"], ["Prismatic Evolutions", "Evolving Skies"]),
    "Mewtwo": (["mewtu"], ["Destined Rivals", "151"]),
    "Mew": (["roze kat", "roze katje", "pink cat"], ["151", "Fusion Strike"]),
    "Gengar": (["ectoplasma", "paarse geest", "paars spook", "purple ghost"], ["Fusion Strike"]),
    "Snorlax": (["relaxo", "ronflex", "slapende beer", "dikke beer", "sleeping bear"], []),
    "Blastoise": (["turtok", "tortank", "schildpad", "turtle", "waterschildpad"], ["151"]),
    "Venusaur": (["bisaflor", "florizarre"], ["151"]),
    "Squirtle": (["schiggy", "schildpadje"], ["151"]),
    "Bulbasaur": (["bisasam", "bulbizarre"], ["151"]),
    "Charmander": (["glumanda", "salameche"], ["151"]),
    "Gyarados": (["garados", "leviator", "blauwe draak"], []),
    "Greninja": (["quajutsu", "amphinobi", "ninja kikker", "kikker", "ninja frog"], ["Twilight Masquerade"]),
    "Ogerpon": ([], ["Twilight Masquerade"]),
    "Terapagos": ([], ["Stellar Crown"]),
    "Pecharunt": ([], ["Shrouded Fable"]),
    "Rayquaza": (["groene draak", "green dragon"], ["Evolving Skies"]),
    "Lugia": ([], ["Silver Tempest"]),
    "Giratina": ([], ["Lost Origin"]),
    "Arceus": ([], ["Brilliant Stars", "Crown Zenith"]),
    "Lucario": ([], ["Mega Evolution"]),
    "Gardevoir": ([], ["Mega Evolution"]),
    "Zekrom": ([], ["Black Bolt"]),
    "Reshiram": ([], ["White Flare"]),
    "Team Rocket": (["rocket", "raket"], ["Destined Rivals"]),
}

# ---------- words that mean the same ----------
SAME_WORDS = [
    ("collection", "collectie", "kollektion", "verzameling"), ("special", "speciaal", "speciale", "spezial"),
    ("premium", "luxe"), ("ultra", "upc"), ("shiny", "glimmend", "glimmende", "schillernd"), ("binder", "map", "verzamelmap", "album"),
    ("poster", "posters"), ("figure", "figuur", "figur"), ("mini", "kleine", "klein", "small"),
    ("super", "groot", "grote", "large"), ("surprise", "verrassing"),
    ("sleeved", "ingepakt"), ("evolutions", "evolution", "evoluties", "evolutie", "entwicklungen"),
]

# ---------- words that say nothing about which product it is ----------
IGNORE = set("""
de het een en of van voor met zonder in op aan bij uit om te die dat deze dit is zijn was er ik je jij we wij hij zij ze mijn
wil wilde zoek zoeken zoekt gezocht vind vinden heb hebben heeft graag iets ding dingen zoiets soort paar waar wat welke hoe
nieuw nieuwe nieuwste laatste oude product producten set sets serie series waarop waarin staat staan zit zitten erop erin
voorop plaatje heet heten genaamd naam weet niet meer kopen koop volgens mij kaart kaarten card cards karten goedkoop goedkope duur dure zo als ook maar dan nog wel kan kun kunnen
the a an and or of for with without on at from to that this these is are was i you we my want looking look search find have
has some something thing kind which what where how new newest latest old product products called name buy one it its
der die das ein eine und oder von fur mit ohne im auf bei ich suche mein neu neue alte
""".split())

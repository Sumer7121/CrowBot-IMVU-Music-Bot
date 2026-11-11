"""Persistent collectible cards and tiered-ticket inventory."""
import random
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from bot.card_players import CardPlayer

LEGACY_PET_NAMES = {
    "cat": {
        "common": ["Mochi","Shadow","Biscuit","Luna","Oliver","Mittens","Whiskers","Pumpkin","Smokey","Pebbles","Patches","Marmalade","Clover","Peaches","Dusty","Mango","Cookie","Hazel","Poppy","Sprout","Chai","Waffles","Button","Toffee"],
        "rare": ["Snowball","Nori","Silver Tabby","Velvet Paws","Midnight Maine Coon","Arctic Siamese","Golden Bengal","Sapphire Ragdoll","Jade Sphynx","Twilight Calico","Marble Persian","Frosty Lynx","Ruby Tuxedo","Dusk Abyssinian","Moonlit Munchkin","Amber Scottish Fold"],
        "epic": ["Stardust","Crystal Lynx","Aurora Bengal","Emerald Panther","Thunder Whiskers","Glacier Ragdoll","Cosmic Calico","Mystic Savannah","Silver Mooncat","Royal Snow Leopard"],
        "legendary": ["Moonwhisker","Phantom Panther","Celestial Lioness","Sunflare Lynx","Eclipse Tiger","Shiny Stardust","Nebula Panther","Prismatic Sphinx"],
    },
    "dog": {
        "common": ["Buddy","Coco","Barkley","Max","Bailey","Charlie","Daisy","Teddy","Piper","Scout","Rocky","Nala","Honey","Finn","Lucky","Rover","Penny","Marley","Rusty","Oreo","Ziggy","Sunny","Maple","Archie"],
        "rare": ["Silver Husky","Golden Retriever","Blue Merle Collie","Arctic Samoyed","Chocolate Labrador","Speckled Dalmatian","Ruby Poodle","White Shepherd","Marshmallow Maltese","Royal Beagle","Midnight Doberman","Copper Corgi","Sable Shiba","Frost Foxhound","Velvet Spaniel","Spotted Terrier"],
        "epic": ["Thunderpaw","Royal Corgi","Lightning Husky","Crystal Akita","Storm Chaser Collie","Glacier Shepherd","Amber Wolfdog","Silver Samoyed","Meteor Shiba","Diamond Dalmatian"],
        "legendary": ["Aurora Wolfhound","Starlight Shiba","Celestial Husky","Golden Phoenix Retriever","Eclipse Wolfdog","Shiny Thunderpaw","Nebula Corgi","Prismatic Shepherd"],
    },
    "bird": {
        "common": ["Pip","Kiwi","Peep","Doodle","Bluebell","Chirpy","Feather","Sproutlet","Skittles","Bubbles","Goldie","Tweet","Poppywing","Saffron","Nibbles","Fluffy","Cloverwing","Pebblebeak","Sunnyfinch","Mangolet","Tiki","Wren","Biscuitbeak","Dewdrop"],
        "rare": ["Azure Macaw","Moonlit Cockatiel","Ruby Finch","Silver Canary","Violet Lorikeet","Golden Conure","Cloud Budgie","Jade Parakeet","Coral Lovebird","Frosty Owl","Scarlet Tanager","Dusk Starling","Opal Dove","Royal Robin","Midnight Raven","Arctic Puffin"],
        "epic": ["Thunderwing","Aurora Phoenix","Crystal Harpy","Emerald Macaw","Stormfeather","Glacier Owl","Cosmic Hummingbird","Mystic Swan","Silver Roc","Diamond Albatross"],
        "legendary": ["Celestial Phoenix","Prismatic Peacock","Nebula Raven","Sunflare Eagle","Eclipse Owl","Shiny Thunderwing","Starfire Roc","Moonfeather Phoenix"],
    },
}

RARITY_WEIGHT = {"common": 35, "uncommon": 40, "rare": 17, "epic": 7.5, "legendary": 0.5}
RARITY_RANK = {name: i for i, name in enumerate(RARITY_WEIGHT)}

TICKET_LABELS = {"steal": "Steal Ticket", "defend": "Defense Ticket", "sacrifice": "Sacrifice Card"}
TICKET_TYPES = tuple(TICKET_LABELS)
TICKET_TYPE_WEIGHT = {"steal": 40, "defend": 40, "sacrifice": 20}
TICKET_DROP_CHANCE = 0.10

# Curated name stems and animal forms produce a stable, exactly 1,000-card
# original creature catalog.
PREFIXES = (
    ("Water", "water", "Riptide", 0),
    ("Fire", "fire", "Cinder", 0),
    ("Storm", "storm", "Cyclone", 1),
    ("Shadow", "shadow", "Night Pounce", 2),
    ("Wind", "wind", "Crosswind", 0),
    ("Lightning", "lightning", "Thunder Dive", 1),
    ("Forest", "nature", "Root Snare", 0),
    ("Electric", "electric", "Static Howl", 1),
    ("Abyss", "abyss", "Pressure Crush", 2),
    ("Stone", "earth", "Bastion", 0),
    ("Moon", "moon", "Lunar Gleam", 1),
    ("Frost", "ice", "Glacier Rush", 0),
    ("Solar", "light", "Solar Flash", 1),
    ("Iron", "metal", "Iron Guard", 0),
    ("Tide", "water", "Tidal Coil", 0),
    ("Crystal", "crystal", "Shard Burst", 2),
    ("Ember", "fire", "Spark Sprint", 0),
    ("Venom", "poison", "Venom Mist", 1),
    ("Star", "cosmic", "Starfall", 2),
    ("Magma", "lava", "Eruption", 1),
)
NAME_STEMS = {
    "Water": ("Aqua", "Riptide", "Tideborn"),
    "Fire": ("Pyro", "Cinder", "Flareborn"),
    "Storm": ("Thundra", "Tempest", "Stormveil"),
    "Shadow": ("Nightshade", "Gloam", "Dreadveil"),
    "Wind": ("Gale", "Skybound", "Whirlwind"),
    "Lightning": ("Volt", "Thunderclap", "Sparkborn"),
    "Forest": ("Verdant", "Wildroot", "Briar"),
    "Electric": ("Neon", "Arcflash", "Pulseborn"),
    "Abyss": ("Abyssal", "Voidtide", "Deepveil"),
    "Stone": ("Terra", "Flint", "Mountainheart"),
    "Moon": ("Lunar", "Moonglow", "Moonveil"),
    "Frost": ("Glacial", "Snowdrift", "Icebound"),
    "Solar": ("Radiant", "Sunflare", "Daybreak"),
    "Iron": ("Ironclad", "Forged", "Steelheart"),
    "Tide": ("Brine", "Surgebound", "Seaborn"),
    "Crystal": ("Prism", "Shardborn", "Glassfire"),
    "Ember": ("Ashen", "Sear", "Emberheart"),
    "Venom": ("Venomfang", "Toxic", "Viper"),
    "Star": ("Astral", "Starfall", "Cometborn"),
    "Magma": ("Pyroclast", "Lavaforged", "Embercore"),
}

SPECIES = (
    ("cat", "Cat", "🐈", "feline", "Whisker Pounce", "common", "small"),
    ("lion", "Lion", "🦁", "feline", "Royal Pounce", "rare", "large"),
    ("tiger", "Tiger", "🐅", "feline", "Stripe Rush", "rare", "large"),
    ("panther", "Panther", "🐈‍⬛", "feline", "Shadow Leap", "rare", "large"),
    ("leopard", "Leopard", "🐆", "feline", "Spotted Dash", "uncommon", "medium"),
    ("dog", "Dog", "🐕", "canine", "Loyal Guard", "common", "small"),
    ("wolf", "Wolf", "🐺", "canine", "Pack Howl", "uncommon", "large"),
    ("fox", "Fox", "🦊", "canine", "Clever Feint", "uncommon", "small"),
    ("bear", "Bear", "🐻", "bear", "Crushing Hug", "rare", "large"),
    ("rabbit", "Rabbit", "🐇", "rabbit", "Lucky Hop", "common", "small"),
    ("stag", "Stag", "🦌", "forest", "Antler Guard", "uncommon", "large"),
    ("eagle", "Eagle", "🦅", "bird", "Talon Dive", "uncommon", "medium"),
    ("heron", "Heron", "🐦", "bird", "Reedstep", "common", "medium"),
    ("raven", "Raven", "🐦‍⬛", "bird", "Clever Caw", "uncommon", "small"),
    ("owl", "Owl", "🦉", "bird", "Silent Sweep", "uncommon", "small"),
    ("dragon", "Dragon", "🐉", "dragon", "Element Breath", "legendary", "mythic"),
    ("tide drake", "Tide Drake", "🐉", "dragon", "Tidal Coil", "epic", "large"),
    ("ember wyrm", "Ember Wyrm", "🐉", "dragon", "Cinder Spiral", "epic", "large"),
    ("hydra", "Hydra", "🐍", "dragon", "Threefold Surge", "legendary", "mythic"),
    ("phoenix", "Phoenix", "🐦‍🔥", "phoenix", "Rebirth Flare", "legendary", "mythic"),
    ("tyrannosaurus", "Tyrannosaurus Rex", "🦖", "dinosaur", "Apex Bite", "legendary", "giant"),
    ("triceratops", "Triceratops", "🦕", "dinosaur", "Horn Rush", "epic", "large"),
    ("stegosaurus", "Stegosaurus", "🦕", "dinosaur", "Plate Wall", "rare", "large"),
    ("velociraptor", "Velociraptor", "🦖", "dinosaur", "Quick Claw", "rare", "small"),
    ("spinosaurus", "Spinosaurus", "🦖", "dinosaur", "Sail Surge", "epic", "giant"),
    ("ankylosaurus", "Ankylosaurus", "🦕", "dinosaur", "Tail Mace", "epic", "large"),
    ("brachiosaurus", "Brachiosaurus", "🦕", "dinosaur", "Canopy Reach", "epic", "giant"),
    ("diplodocus", "Diplodocus", "🦕", "dinosaur", "Longtail Sweep", "rare", "giant"),
    ("allosaurus", "Allosaurus", "🦖", "dinosaur", "Razor Lunge", "epic", "large"),
    ("carnotaurus", "Carnotaurus", "🦖", "dinosaur", "Horned Sprint", "uncommon", "large"),
    ("parasaurolophus", "Parasaurolophus", "🦕", "dinosaur", "Echo Crest", "uncommon", "large"),
    ("pachycephalosaurus", "Pachycephalosaurus", "🦕", "dinosaur", "Dome Bash", "uncommon", "medium"),
    ("iguanodon", "Iguanodon", "🦕", "dinosaur", "Thumb Spike", "uncommon", "large"),
    ("therizinosaurus", "Therizinosaurus", "🦕", "dinosaur", "Longclaw Sweep", "epic", "large"),
    ("deinonychus", "Deinonychus", "🦖", "dinosaur", "Sickle Claw", "uncommon", "small"),
    ("utahraptor", "Utahraptor", "🦖", "dinosaur", "Pack Pounce", "epic", "large"),
    ("giganotosaurus", "Giganotosaurus", "🦖", "dinosaur", "Titan Bite", "epic", "giant"),
    ("styracosaurus", "Styracosaurus", "🦕", "dinosaur", "Frill Charge", "uncommon", "large"),
    ("compsognathus", "Compsognathus", "🦖", "dinosaur", "Swift Scurry", "common", "small"),
    ("microraptor", "Microraptor", "🦖", "dinosaur", "Feather Glide", "uncommon", "small"),
    ("apatosaurus", "Apatosaurus", "🦕", "dinosaur", "Thunder Tail", "epic", "giant"),
    ("argentinosaurus", "Argentinosaurus", "🦕", "dinosaur", "Colossus Stride", "epic", "giant"),
    ("corythosaurus", "Corythosaurus", "🦕", "dinosaur", "Crested Call", "uncommon", "large"),
    ("edmontosaurus", "Edmontosaurus", "🦕", "dinosaur", "River Herd Rush", "uncommon", "large"),
    ("gallimimus", "Gallimimus", "🦖", "dinosaur", "Fleetfoot Dash", "uncommon", "medium"),
    ("oviraptor", "Oviraptor", "🦖", "dinosaur", "Nest Guardian", "uncommon", "small"),
    ("protoceratops", "Protoceratops", "🦕", "dinosaur", "Desert Frill", "uncommon", "small"),
    ("ceratosaurus", "Ceratosaurus", "🦖", "dinosaur", "Horned Ambush", "uncommon", "large"),
    ("dilophosaurus", "Dilophosaurus", "🦖", "dinosaur", "Twin Crest Cry", "uncommon", "large"),
    ("maiasaura", "Maiasaura", "🦕", "dinosaur", "Nurturing Herd", "uncommon", "large"),
)

assert len(PREFIXES) == 20 and len(SPECIES) == 50


def rank_stars(tier):
    return "★" * (RARITY_RANK[tier] + 1)


def _card_rarity(base_tier, element_bonus, size):
    tiers = tuple(RARITY_WEIGHT)
    # Legends stay scarce: only naturally legendary species with the rarest
    # element families keep the top tier. Giant bodies nudge cards upward,
    # while other creatures can rise only as far as Epic.
    if base_tier == "legendary":
        return "legendary" if element_bonus >= 2 else "epic"
    size_bonus = 1 if size in {"giant", "mythic"} else 0
    rare_element_bonus = 1 if element_bonus >= 2 else 0
    rank = RARITY_RANK[base_tier] + rare_element_bonus + size_bonus
    return tiers[min(RARITY_RANK["epic"], rank)]

LEGENDARY_TITLES = {
    ("Shadow", "Dragon"): "Eclipse Sovereign",
    ("Abyss", "Dragon"): "Voidflare",
    ("Crystal", "Dragon"): "Prismheart",
    ("Star", "Dragon"): "Astral Crown",
    ("Shadow", "Hydra"): "Nightmare Crown",
    ("Abyss", "Hydra"): "Leviathan's Ruin",
    ("Crystal", "Hydra"): "Shardstorm",
    ("Star", "Hydra"): "Worldcoil",
    ("Shadow", "Phoenix"): "Nightfire Reborn",
    ("Abyss", "Phoenix"): "Voidwing",
    ("Crystal", "Phoenix"): "Glassfire",
    ("Star", "Phoenix"): "Celestial Ash",
    ("Shadow", "Tyrannosaurus Rex"): "Dreadmaw, the Eclipse King",
    ("Abyss", "Tyrannosaurus Rex"): "Voidfang, the World Eater",
    ("Crystal", "Tyrannosaurus Rex"): "Shardback, the Titan Breaker",
    ("Star", "Tyrannosaurus Rex"): "Starfall, the Ancient Apex",
}

THEMED_CREATURES = (
    ("gothic_mermaid", "Gothic Mermaid", "🧜‍♀️", "mermaid", "gothic", "Black Tide Ballad", "epic", "medium"),
    ("moonveil_mermaid", "Moonveil Mermaid", "🧜‍♀️", "mermaid", "moon", "Silver Current", "rare", "medium"),
    ("blackwater_mermaid", "Blackwater Mermaid", "🧜‍♀️", "mermaid", "abyss", "Deepwater Lullaby", "epic", "medium"),
    ("emo_cat", "Emo Cat", "🐈‍⬛", "feline", "emo", "Rainy-Day Pounce", "uncommon", "small"),
    ("midnight_emo_cat", "Midnight Emo Cat", "🐈‍⬛", "feline", "dusk", "Velvet Pawstep", "rare", "small"),
    ("graveyard_raven", "Graveyard Raven", "🐦‍⬛", "bird", "gothic", "Cemetery Chorus", "rare", "small"),
    ("velvet_bat", "Velvet Bat", "🦇", "bat", "gothic", "Velvet Night Flight", "rare", "small"),
    ("phantom_moth", "Phantom Moth", "🦋", "moth", "shadow", "Lantern Drift", "uncommon", "small"),
    ("punk_raccoon", "Punk Raccoon", "🦝", "raccoon", "punk", "Bin-Raid Rebellion", "uncommon", "small"),
    ("neon_axolotl", "Neon Axolotl", "🦎", "sea", "neon", "Glowfin Escape", "uncommon", "small"),
    ("mourning_dove", "Mourning Dove", "🕊️", "bird", "gothic", "Midnight Lament", "uncommon", "small"),
    ("gloam_wolf", "Gloam Wolf", "🐺", "canine", "shadow", "Eclipse Howl", "rare", "large"),
)

# Card IDs are permanent. Assign a new ID when adding a card.
THEMED_COLLECTIONS = {
    "disney": ("Disney Princess", (
        ("B1101", "Snow White", "uncommon"),
        ("B1102", "Cinderella", "rare"),
        ("B1103", "Aurora", "uncommon"),
        ("B1104", "Ariel", "rare"),
        ("B1105", "Belle", "rare"),
        ("B1106", "Jasmine", "rare"),
        ("B1107", "Pocahontas", "uncommon"),
        ("B1108", "Mulan", "epic"),
        ("B1109", "Tiana", "rare"),
        ("B1110", "Rapunzel", "epic"),
        ("B1111", "Merida", "uncommon"),
        ("B1112", "Moana", "legendary"),
        ("B1113", "Raya", "common"),
    )),
    "barbie": ("Barbie", (
        ("B1201", "Classic Barbie", "uncommon"),
        ("B1202", "Dreamhouse Barbie", "rare"),
        ("B1203", "Malibu Barbie", "common"),
        ("B1204", "Astronaut Barbie", "epic"),
        ("B1205", "Ballerina Barbie", "rare"),
        ("B1206", "Doctor Barbie", "uncommon"),
        ("B1207", "Vet Barbie", "common"),
        ("B1208", "Rock Star Barbie", "epic"),
        ("B1209", "Mermaid Barbie", "legendary"),
        ("B1210", "Fashion Designer Barbie", "rare"),
        ("B1211", "Pilot Barbie", "uncommon"),
        ("B1212", "Surfer Barbie", "common"),
    )),
    "kpop": ("K-pop Singers", (
        ("B1301", "Jungkook", "legendary"),
        ("B1302", "Jimin", "epic"),
        ("B1303", "V (BTS)", "rare"),
        ("B1304", "Jin", "uncommon"),
        ("B1305", "RM", "uncommon"),
        ("B1306", "SUGA", "rare"),
        ("B1307", "j-hope", "uncommon"),
        ("B1308", "Lisa", "epic"),
        ("B1309", "Jennie", "epic"),
        ("B1310", "Rosé", "rare"),
        ("B1311", "Jisoo", "rare"),
        ("B1312", "IU", "legendary"),
        ("B1313", "Nayeon", "common"),
        ("B1314", "Taeyeon", "common"),
        ("B1315", "Baekhyun", "common"),
    )),
}


CARD_DROP_FILTERS = {"cat", "dog", "bird", "dinosaur", "dragon", *THEMED_COLLECTIONS}

def _creature_name(prefix, prefix_trait, animal, species_index, prefix_index):
    stems = NAME_STEMS[prefix]
    stem = stems[(species_index + prefix_index) % len(stems)]
    style = (species_index + prefix_index) % 5
    styles = (
        f"{stem} {animal}",
        f"{animal} of {prefix} Realm",
        f"{prefix_trait} {animal}",
        f"The {stem} {animal}",
        f"{animal} of {stem}",
    )
    return styles[style]

def _build_catalog():
    cards = []
    used_names = set()
    index = 0
    size_power = {"small": 0, "medium": 4, "large": 8, "giant": 12, "mythic": 10}
    rarity_power = {"common": 20, "uncommon": 35, "rare": 50,
                    "epic": 70, "legendary": 90}
    for prefix_index, (prefix, element, prefix_trait, rarity_bonus) in enumerate(PREFIXES):
        for species_index, (key, animal, emoji, family, animal_trait, base_tier, size) in enumerate(SPECIES):
            index += 1
            base_name = f"{prefix} {animal}"
            rarity = _card_rarity(base_tier, rarity_bonus, size)
            creature_name = _creature_name(prefix, prefix_trait, animal, species_index, prefix_index)
            title = LEGENDARY_TITLES.get((prefix, animal)) if rarity == "legendary" else None
            name = f"{title} — {creature_name}" if title else creature_name
            if name.casefold() in used_names:
                name = f"{name} ({base_name})"
            used_names.add(name.casefold())
            power = min(99, rarity_power[rarity] + size_power[size] + ((index * 13) % 7))
            cards.append((key, name, emoji, rarity, f"B{index:04d}",
                          element, f"{prefix_trait} {animal_trait}", power, family, size, base_name))
    for key, name, emoji, family, element, trait, base_tier, size in THEMED_CREATURES:
        index += 1
        rarity = _card_rarity(base_tier, 0, size)
        if name.casefold() in used_names:
            name = f"{name} the Unusual"
        used_names.add(name.casefold())
        power = min(99, rarity_power[rarity] + size_power[size] + ((index * 13) % 7))
        cards.append((key, name, emoji, rarity, f"B{index:04d}",
                      element, trait, power, family, size, name))
    for key, (collection_name, entries) in THEMED_COLLECTIONS.items():
        for card_id, name, rarity in entries:
            cards.append((key, name, "", rarity, card_id, collection_name,
                          "", rarity_power[rarity], key, "medium", name))
    return tuple(cards)

CATALOG = _build_catalog()
# Base names are aliases and may collide across themed cards. Keep the first
# catalog entry for each alias; display names and card IDs remain unique.
CATALOG_BY_BASE_NAME = {}
for card in CATALOG:
    CATALOG_BY_BASE_NAME.setdefault(card[10].casefold(), card)
CATALOG_BY_NAME = dict(CATALOG_BY_BASE_NAME)
CATALOG_BY_NAME.update({card[1].casefold(): card for card in CATALOG})
CATALOG_BY_ID = {card[4].casefold(): card for card in CATALOG}
assert (len(CATALOG) == len({card[1].casefold() for card in CATALOG})
        == len(CATALOG_BY_ID))

LEGACY_FAMILY = {"cat": "feline", "dog": "canine", "bird": "bird"}
def _legacy_name_map():
    mapping = {}
    for kind, groups in LEGACY_PET_NAMES.items():
        family = LEGACY_FAMILY[kind]
        for rarity, old_names in groups.items():
            candidates = [card for card in CATALOG
                          if card[8] == family and card[3] == rarity]
            if not candidates:
                candidates = [card for card in CATALOG if card[8] == family]
            for i, old_name in enumerate(old_names):
                mapping[old_name.casefold()] = candidates[i % len(candidates)][1]
    return mapping

LEGACY_NAME_MAP = _legacy_name_map()

class CollectibleDrops:
    PAGE_SIZE = 4
    def __init__(self, database_path=None, rng=None, clock=None):
        self.rng = rng or random.Random()
        self.clock = clock or time.monotonic
        self.active = None
        self._auto_drop_intervals = {
            "creature": (12 * 60, 30 * 60),
            "steal": (20 * 60, 40 * 60),
            "defend": (25 * 60, 45 * 60),
            "sacrifice": (45 * 60, 75 * 60),
        }
        self._auto_drop_due = {}
        for kind in self._auto_drop_intervals:
            self._reset_auto_drop(kind)
        self.database_path = str(database_path or
            (Path(__file__).resolve().parent.parent / "data" / "crowbot_collectibles.sqlite"))
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS collections (
                player TEXT NOT NULL, item TEXT NOT NULL, quantity INTEGER NOT NULL,
                PRIMARY KEY (player, item))""")
            db.execute("""CREATE TABLE IF NOT EXISTS ticket_inventory (
                player TEXT NOT NULL, ticket_type TEXT NOT NULL, tier TEXT NOT NULL,
                quantity INTEGER NOT NULL, PRIMARY KEY (player, ticket_type, tier))""")
            db.execute("""CREATE TABLE IF NOT EXISTS protected_cards (
                player TEXT NOT NULL, item TEXT NOT NULL, quantity INTEGER NOT NULL,
                PRIMARY KEY (player, item))""")
            db.execute("""CREATE TABLE IF NOT EXISTS card_account_ids (
                customer_id TEXT PRIMARY KEY, account_username TEXT NOT NULL)""")
            self._migrate_legacy_collections(db)
            db.commit()

    def resolve_card_account(self, account_username, customer_id):
        if not re.fullmatch(r"[1-9][0-9]{0,14}", customer_id):
            return account_username
        with closing(sqlite3.connect(self.database_path)) as db, db:
            new_link = False
            if account_username:
                new_link = db.execute("""INSERT OR IGNORE INTO card_account_ids
                    (customer_id, account_username) VALUES (?, ?)""",
                           (customer_id, account_username)).rowcount == 1
            linked = db.execute("""SELECT account_username FROM card_account_ids
                WHERE customer_id = ?""", (customer_id,)).fetchone()
            if not linked:
                return ""
            linked_account = linked[0]
            if not account_username:
                return linked_account
            if linked_account.casefold() != account_username.casefold():
                return account_username
            if not new_link:
                return linked_account

            old_key = "imvu-cid:" + customer_id
            new_key = "imvu-account:" + linked_account.casefold()
            for table, columns in (
                ("collections", "item"),
                ("ticket_inventory", "ticket_type, tier"),
                ("protected_cards", "item"),
            ):
                db.execute(f"""INSERT INTO {table} (player, {columns}, quantity)
                    SELECT ?, {columns}, quantity FROM {table} WHERE player = ?
                    ON CONFLICT (player, {columns})
                    DO UPDATE SET quantity = quantity + excluded.quantity""",
                           (new_key, old_key))
                db.execute(f"DELETE FROM {table} WHERE player = ?", (old_key,))
            return linked_account

    @staticmethod
    def _migrate_legacy_collections(db):
        for player, old_name, quantity in db.execute(
                "SELECT player,item,quantity FROM collections").fetchall():
            new_name = LEGACY_NAME_MAP.get(old_name.casefold())
            if not new_name:
                continue
            db.execute("""INSERT INTO collections (player,item,quantity) VALUES (?,?,?)
                          ON CONFLICT(player,item) DO UPDATE SET quantity=quantity+excluded.quantity""",
                       (player, new_name, quantity))
            db.execute("DELETE FROM collections WHERE player=? AND item=?",
                       (player, old_name))

    @staticmethod
    def _player(username):
        if isinstance(username, CardPlayer):
            return username.key
        return str(username or "").strip().casefold()

    @staticmethod
    def _rank(tier):
        return RARITY_RANK.get(str(tier or "").casefold(), -1)

    def _reset_auto_drop(self, kind):
        minimum, maximum = self._auto_drop_intervals[kind]
        self._auto_drop_due[kind] = self.clock() + self.rng.randint(minimum, maximum)

    def next_auto_drop_kind(self):
        return min(self._auto_drop_due, key=self._auto_drop_due.get)

    def next_auto_drop_delay_ms(self):
        delay = self._auto_drop_due[self.next_auto_drop_kind()] - self.clock()
        return max(1000, int(delay * 1000))

    def spawn_scheduled_drop(self):
        """Fire the independently scheduled animal or ability-ticket drop."""
        now = self.clock()
        due = [kind for kind, deadline in self._auto_drop_due.items()
               if deadline <= now]
        if not due:
            return None
        kind = min(due, key=lambda item: self._auto_drop_due[item])
        self._reset_auto_drop(kind)
        if self.active is not None:
            return None
        if kind == "creature":
            return self.spawn(allow_random_ticket=False)
        return self.spawn(ticket_type=kind)

    def spawn(self, species=None, ticket_type=None, tier=None, allow_random_ticket=True):
        if self.active is not None:
            return None
        if ticket_type:
            if ticket_type == "random":
                ticket_type = self.rng.choices(
                    list(TICKET_TYPE_WEIGHT), weights=list(TICKET_TYPE_WEIGHT.values()), k=1
                )[0]
            if ticket_type not in TICKET_TYPES:
                return None
            if ticket_type == "sacrifice":
                available_tiers = [name for name in RARITY_WEIGHT if name != "legendary"]
                if tier == "legendary":
                    return None
            else:
                available_tiers = list(RARITY_WEIGHT)
            tier = tier or self.rng.choices(
                available_tiers,
                weights=[RARITY_WEIGHT[name] for name in available_tiers], k=1
            )[0]
            self.active = {"kind": "ticket", "ticket_type": ticket_type,
                           "tier": tier, "deadline": self.clock() + 90}
            return self.render_ticket(ticket_type, tier) + "\nType !catch to claim it! (90s)"
        if species == "ticket":
            return self.spawn(ticket_type="random", tier=tier)
        if species and species not in CARD_DROP_FILTERS:
            return None
        if species is None and allow_random_ticket and self.rng.random() < TICKET_DROP_CHANCE:
            return self.spawn(ticket_type="random")
        candidates = [card for card in CATALOG
                      if species is None or species in (card[0], card[8])]
        available_rarities = {card[3] for card in candidates}
        if tier is None:
            tiers = [name for name in RARITY_WEIGHT if name in available_rarities]
            tier = self.rng.choices(tiers, weights=[RARITY_WEIGHT[name] for name in tiers], k=1)[0]
        choices = [card for card in candidates if card[3] == tier]
        if not choices:
            return None
        card = self.rng.choice(choices)
        self.active = {"kind": "animal", "card": card, "deadline": self.clock() + 90}
        return self.render_card(card) + "\nType !catch to claim it! (90s)"

    @staticmethod
    def render_card(card):
        return f"{card[4]} · {card[1]} · {rank_stars(card[3])}"

    @staticmethod
    def render_ticket(ticket_type, tier):
        return f"{TICKET_LABELS[ticket_type]} · {rank_stars(tier)}"

    def catch(self, username):
        player = self._player(username)
        if not player:
            return "A username is required."
        if not self.active:
            return "No drop right now! Watch the room for a surprise."
        drop = self.active
        if self.clock() > drop["deadline"]:
            self.active = None
            return "💨 That drop escaped! Next time!"
        self.active = None
        with closing(sqlite3.connect(self.database_path)) as db:
            if drop["kind"] == "ticket":
                db.execute("""INSERT INTO ticket_inventory (player,ticket_type,tier,quantity)
                              VALUES (?,?,?,1) ON CONFLICT(player,ticket_type,tier)
                              DO UPDATE SET quantity=quantity+1""",
                           (player, drop["ticket_type"], drop["tier"]))
                db.commit()
                return (self.render_ticket(drop["ticket_type"], drop["tier"])
                        + f"\n🎉 {username} caught it! See !collection for your tickets.")
            card = drop["card"]
            db.execute("""INSERT INTO collections (player,item,quantity) VALUES (?,?,1)
                          ON CONFLICT(player,item) DO UPDATE SET quantity=quantity+1""",
                       (player, card[1]))
            db.commit()
        return f"🎉 {username} caught a card!\n{self.render_card(card)}"

    def ticket_counts(self, username):
        player = self._player(username)
        with closing(sqlite3.connect(self.database_path)) as db:
            rows = db.execute("""SELECT ticket_type,tier,quantity FROM ticket_inventory
                                 WHERE player=? ORDER BY ticket_type,tier""",
                              (player,)).fetchall()
        return {(kind, tier): qty for kind, tier, qty in rows}

    def spend_ticket(self, username, ticket_type, tier):
        player = self._player(username)
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT quantity FROM ticket_inventory
                                WHERE player=? AND ticket_type=? AND tier=?""",
                             (player, ticket_type, tier)).fetchone()
            if not row or row[0] < 1:
                db.rollback()
                return False
            if row[0] == 1:
                db.execute("""DELETE FROM ticket_inventory
                              WHERE player=? AND ticket_type=? AND tier=?""",
                           (player, ticket_type, tier))
            else:
                db.execute("""UPDATE ticket_inventory SET quantity=quantity-1
                              WHERE player=? AND ticket_type=? AND tier=?""",
                           (player, ticket_type, tier))
            db.commit()
        return True

    def has_eligible_pet(self, username, max_tier, unshielded=False):
        player = self._player(username)
        max_rank = self._rank(max_tier)
        with closing(sqlite3.connect(self.database_path)) as db:
            rows = db.execute("SELECT item,quantity FROM collections WHERE player=?",
                              (player,)).fetchall()
            protected = dict(db.execute(
                "SELECT item,quantity FROM protected_cards WHERE player=?", (player,)
            ).fetchall()) if unshielded else {}
        return any(item.casefold() in CATALOG_BY_NAME and
                   self._rank(CATALOG_BY_NAME[item.casefold()][3]) <= max_rank and
                   qty - protected.get(item, 0) > 0 for item, qty in rows)

    def choose_owned_card(self, username):
        player = self._player(username)
        with closing(sqlite3.connect(self.database_path)) as db:
            rows = db.execute("SELECT item,quantity FROM collections WHERE player=?",
                              (player,)).fetchall()
        owned = [(CATALOG_BY_NAME[item.casefold()], qty) for item, qty in rows
                 if item.casefold() in CATALOG_BY_NAME and qty > 0]
        if not owned:
            return None
        return self.rng.choices([card for card, _ in owned],
                                weights=[qty for _, qty in owned], k=1)[0]

    def steal_card(self, winner, loser, reference):
        """Spend a matching ticket to take an unshielded copy or break one shield."""
        winner_key, loser_key = self._player(winner), self._player(loser)
        if winner_key == loser_key:
            return "You cannot steal a card from yourself."
        card = self.lookup_card(reference)
        if not card:
            return "Card not found. Use the B#### ID from the owner's collection."
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""SELECT item,quantity FROM collections
                                  WHERE player=?""", (loser_key,)).fetchall()
            owned_item = None
            protected_item = None
            for item, quantity in rows:
                stored_card = CATALOG_BY_NAME.get(item.casefold())
                if not stored_card or stored_card[4] != card[4] or quantity <= 0:
                    continue
                shielded = db.execute("""SELECT quantity FROM protected_cards
                                         WHERE player=? AND item=?""",
                                      (loser_key, item)).fetchone()
                shields = shielded[0] if shielded else 0
                if quantity > shields:
                    owned_item = item
                    break
                protected_item = item
            if owned_item is None and protected_item is None:
                return f"{loser} has no copy of {card[4]}."
            ticket = db.execute("""SELECT quantity FROM ticket_inventory
                                   WHERE player=? AND ticket_type='steal' AND tier=?""",
                                (winner_key, card[3])).fetchone()
            if not ticket or ticket[0] < 1:
                db.rollback()
                return f"You need a matching ticket: {self.render_ticket('steal', card[3])}."
            if ticket[0] == 1:
                db.execute("""DELETE FROM ticket_inventory
                              WHERE player=? AND ticket_type='steal' AND tier=?""",
                           (winner_key, card[3]))
            else:
                db.execute("""UPDATE ticket_inventory SET quantity=quantity-1
                              WHERE player=? AND ticket_type='steal' AND tier=?""",
                           (winner_key, card[3]))
            if owned_item is None:
                self._remove_shield(db, loser_key, protected_item)
                db.commit()
                return (f"🛡 {loser} blocked {winner}'s steal. The shield and Steal Ticket were used.\n"
                        f"{self.render_card(card)} stays with {loser}.")
            db.execute("""UPDATE collections SET quantity=quantity-1
                          WHERE player=? AND item=?""", (loser_key, owned_item))
            db.execute("""DELETE FROM collections
                          WHERE player=? AND item=? AND quantity<=0""",
                       (loser_key, owned_item))
            db.execute("""INSERT INTO collections(player,item,quantity) VALUES (?,?,1)
                          ON CONFLICT(player,item) DO UPDATE SET quantity=quantity+1""",
                       (winner_key, card[1]))
            db.commit()
        return f"🎟 {winner} stole one card from {loser}.\n{self.render_card(card)}"

    def steal_random_pet(self, loser, winner, max_tier):
        loser_key, winner_key = self._player(loser), self._player(winner)
        max_rank = self._rank(max_tier)
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT item,quantity FROM collections WHERE player=?",
                              (loser_key,)).fetchall()
            protected = dict(db.execute(
                "SELECT item,quantity FROM protected_cards WHERE player=?", (loser_key,)
            ).fetchall())
            eligible = []
            for item, qty in rows:
                card = CATALOG_BY_NAME.get(item.casefold())
                free = qty - protected.get(item, 0)
                if card and free > 0 and self._rank(card[3]) <= max_rank:
                    eligible.extend([card] * free)
            if not eligible:
                db.rollback()
                return None
            card = self.rng.choice(eligible)
            db.execute("UPDATE collections SET quantity=quantity-1 WHERE player=? AND item=?",
                       (loser_key, card[1]))
            db.execute("DELETE FROM collections WHERE player=? AND item=? AND quantity<=0",
                       (loser_key, card[1]))
            db.execute("""INSERT INTO collections(player,item,quantity) VALUES (?,?,1)
                          ON CONFLICT(player,item) DO UPDATE SET quantity=quantity+1""",
                       (winner_key, card[1]))
            db.commit()
        return card

    def sacrifice_cards(self, username, references):
        """Consume a matching Sacrifice Ticket and 2-3 same-rank cards."""
        player = self._player(username)
        refs = [str(value).strip() for value in (references or []) if str(value).strip()]
        if len(refs) not in (2, 3):
            return "Use !sacrifice <two or three card IDs>."
        chosen = [self.lookup_card(value) for value in refs]
        if any(card is None for card in chosen):
            return "I couldn't find one of those card IDs. Use the B#### ID from !collection."
        tiers = {card[3] for card in chosen}
        if len(tiers) != 1:
            return "Sacrifice cards must all have the same rarity."
        tier = chosen[0][3]
        if tier == "legendary":
            return "★★★★★ cards cannot be sacrificed."
        target_tier = tier if len(chosen) == 2 else tuple(RARITY_WEIGHT)[RARITY_RANK[tier] + 1]
        consumed = {}
        for card in chosen:
            consumed[card[1]] = consumed.get(card[1], 0) + 1
        options = [card for card in CATALOG
                   if card[3] == target_tier and card[4] not in {item[4] for item in chosen}]
        if not options:
            options = [card for card in CATALOG if card[3] == target_tier]
        reward = self.rng.choice(options)

        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            ticket = db.execute("""SELECT quantity FROM ticket_inventory
                                   WHERE player=? AND ticket_type='sacrifice' AND tier=?""",
                                (player, tier)).fetchone()
            if not ticket or ticket[0] < 1:
                db.rollback()
                return f"You need a matching ticket: {self.render_ticket('sacrifice', tier)}."
            for item, amount in consumed.items():
                row = db.execute("""SELECT quantity FROM collections
                                    WHERE player=? AND item=?""", (player, item)).fetchone()
                if not row or row[0] < amount:
                    db.rollback()
                    return f"You don't own enough copies of {item} to sacrifice."
                shielded = db.execute("""SELECT quantity FROM protected_cards
                                         WHERE player=? AND item=?""",
                                      (player, item)).fetchone()
                if row[0] - (shielded[0] if shielded else 0) < amount:
                    db.rollback()
                    return f"Remove {item}'s shield before sacrificing it."
            if ticket[0] == 1:
                db.execute("""DELETE FROM ticket_inventory
                              WHERE player=? AND ticket_type='sacrifice' AND tier=?""",
                           (player, tier))
            else:
                db.execute("""UPDATE ticket_inventory SET quantity=quantity-1
                              WHERE player=? AND ticket_type='sacrifice' AND tier=?""",
                           (player, tier))
            for item, amount in consumed.items():
                remaining = db.execute("""SELECT quantity FROM collections
                                          WHERE player=? AND item=?""",
                                       (player, item)).fetchone()[0] - amount
                if remaining:
                    db.execute("""UPDATE collections SET quantity=?
                                  WHERE player=? AND item=?""", (remaining, player, item))
                else:
                    db.execute("DELETE FROM collections WHERE player=? AND item=?",
                               (player, item))
            db.execute("""INSERT INTO collections (player,item,quantity) VALUES (?,?,1)
                          ON CONFLICT(player,item) DO UPDATE SET quantity=quantity+1""",
                       (player, reward[1]))
            db.commit()
        return f"⚒ Sacrificed {len(chosen)} cards at {rank_stars(tier)}.\n{self.render_card(reward)}"

    def defend_card(self, username, reference):
        card = self.lookup_card(reference)
        if not card:
            return "Card not found. Use its card ID from !collection."
        player = self._player(username)
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            owned = db.execute("SELECT quantity FROM collections WHERE player=? AND item=?",
                               (player, card[1])).fetchone()
            shielded = db.execute("SELECT quantity FROM protected_cards WHERE player=? AND item=?",
                                  (player, card[1])).fetchone()
            if not owned or owned[0] <= (shielded[0] if shielded else 0):
                db.rollback()
                return "You need an unshielded copy of that card."
            ticket = db.execute("""SELECT quantity FROM ticket_inventory
                                   WHERE player=? AND ticket_type='defend' AND tier=?""",
                                (player, card[3])).fetchone()
            if not ticket or ticket[0] < 1:
                db.rollback()
                return f"You need a matching ticket: {self.render_ticket('defend', card[3])}."
            if ticket[0] == 1:
                db.execute("""DELETE FROM ticket_inventory WHERE player=? AND ticket_type='defend' AND tier=?""",
                           (player, card[3]))
            else:
                db.execute("""UPDATE ticket_inventory SET quantity=quantity-1
                              WHERE player=? AND ticket_type='defend' AND tier=?""",
                           (player, card[3]))
            db.execute("""INSERT INTO protected_cards(player,item,quantity) VALUES (?,?,1)
                          ON CONFLICT(player,item) DO UPDATE SET quantity=quantity+1""",
                       (player, card[1]))
            db.commit()
        return f"🛡 Protected against one steal.\n{self.render_card(card)}"

    def unprotect_card(self, username, reference):
        card = self.lookup_card(reference)
        if not card:
            return "Card not found. Use its card ID from !collection."
        player = self._player(username)
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT quantity FROM protected_cards WHERE player=? AND item=?",
                             (player, card[1])).fetchone()
            if not row:
                db.rollback()
                return "That card is not protected."
            self._remove_shield(db, player, card[1])
            db.commit()
        return f"Protection removed.\n{self.render_card(card)}"

    @staticmethod
    def _remove_shield(db, player, item):
        db.execute("""UPDATE protected_cards SET quantity=quantity-1
                      WHERE player=? AND item=?""", (player, item))
        db.execute("""DELETE FROM protected_cards
                      WHERE player=? AND item=? AND quantity<=0""", (player, item))

    @staticmethod
    def lookup_card(reference):
        key = str(reference or "").strip().casefold()
        if key.isascii() and key.isdecimal() and len(key) <= 4:
            key = f"b{int(key):04d}"
        return CATALOG_BY_ID.get(key) or CATALOG_BY_NAME.get(key)

    def collection(self, username, page=1, collection=None, prefix="!"):
        player = self._player(username)
        with closing(sqlite3.connect(self.database_path)) as db:
            rows = db.execute("SELECT item,quantity FROM collections WHERE player=?",
                              (player,)).fetchall()
            tickets = db.execute("""SELECT ticket_type,tier,quantity FROM ticket_inventory
                                    WHERE player=?""", (player,)).fetchall()
            protected = dict(db.execute(
                "SELECT item,quantity FROM protected_cards WHERE player=?", (player,)
            ).fetchall())
        cards = [(CATALOG_BY_NAME[item.casefold()], qty, protected.get(item, 0))
                 for item, qty in rows if item.casefold() in CATALOG_BY_NAME and qty > 0]
        if collection:
            cards = [entry for entry in cards if entry[0][8] == collection]
        rank = RARITY_RANK
        cards.sort(key=lambda row: (rank[row[0][3]], row[0][1].casefold()))
        total = sum(qty for _, qty, _ in cards)
        pages = max(1, (len(cards) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        try:
            page = int(page)
        except (TypeError, ValueError):
            page = 1
        page = max(1, min(page, pages))
        ticket_summary = ", ".join(
            f"{self.render_ticket(kind, tier)} x{qty}" for kind, tier, qty in tickets if qty > 0
        ) or "none"
        label = THEMED_COLLECTIONS[collection][0] if collection else "Collection"
        lines = [f"{username} · {label} · {total} cards · page {page}/{pages}",
                 f"Tickets: {ticket_summary}"]
        selected = cards[(page-1)*self.PAGE_SIZE:page*self.PAGE_SIZE]
        if not selected:
            lines.append("This collection is empty.")
        for card, qty, shielded in selected:
            shield = f" · {shielded} protected" if shielded else ""
            lines.append(f"{self.render_card(card)} x{qty}{shield}")
        command = f"{prefix}collection" + (f" {collection}" if collection else "")
        if page < pages:
            lines.append(f"Next: {command} {page+1}")
        if page > 1:
            lines.append(f"Previous: {command} {page-1}")
        return "\n".join(lines)

    def expired(self):
        if self.active and self.clock() > self.active["deadline"]:
            self.active = None
            return True
        return False

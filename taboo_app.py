"""
Taboo: a Streamlit app to run a virtual Taboo game for a big group.

Run:   streamlit run taboo_app.py

One app, three "views" selected with a URL parameter:
  (none)         Host console. Controls the game. Sees every card. Keep it private.
  ?view=display  Screen-share this one in Teams: timer, clue-giver, live leaderboard.
  ?view=clue     Private page for the current clue-giver (needs a 4-digit PIN).

How it works (the two ideas worth remembering):
  1. SHARED STATE. Each browser tab is a separate Streamlit session, so they can't
     share st.session_state. @st.cache_resource creates ONE Game object per server
     process, and every session reads and writes that same object.
  2. LIVE REFRESH. @st.fragment(run_every=1) re-runs just that function every second,
     so timers and scores update without a full page rerun or a manual refresh.

Optional: set env var TABOO_HOST_PIN (or a Streamlit secret) to password-protect
the host console when the app is deployed somewhere other people can reach.
"""

import html as _html
import math
import os
import random
import threading
import time
import uuid
from dataclasses import dataclass

import streamlit as st

# ---------------------------------------------------------------------------
# CARD DATA: 8 sheets x 20 cards, each sheet 10 Christmas ("X") + 10 IT ("I").
# Round N uses sheet N, so every round keeps the 50/50 mix.
# ---------------------------------------------------------------------------
SHEETS = [
    [
        {"w": "Parade", "t": ["Floats", "Marching", "Band", "Street", "Macy's"], "c": "X"},
        {"w": "Snow Day", "t": ["School", "Closed", "Off", "Cancelled", "Blizzard"], "c": "X"},
        {"w": "Tracking Number", "t": ["Package", "Delivery", "Order", "Shipping", "Where"], "c": "I"},
        {"w": "Command Line", "t": ["Terminal", "Type", "Text", "Black Screen", "Prompt"], "c": "I"},
        {"w": "Stocking", "t": ["Fireplace", "Hang", "Socks", "Fill", "Gifts"], "c": "X"},
        {"w": "Operating System", "t": ["Windows", "Mac", "Linux", "Computer", "Boot"], "c": "I"},
        {"w": "Malware", "t": ["Virus", "Attack", "Ransomware", "Malicious", "Software"], "c": "I"},
        {"w": "Mouse", "t": ["Click", "Cursor", "Scroll", "Pad", "Wheel"], "c": "I"},
        {"w": "Laptop", "t": ["Portable", "Battery", "Lap", "Screen", "Charger"], "c": "I"},
        {"w": "Spreadsheet", "t": ["Excel", "Rows", "Columns", "Cells", "Formula"], "c": "I"},
        {"w": "Nutcracker", "t": ["Ballet", "Wooden", "Soldier", "Walnut", "Tchaikovsky"], "c": "X"},
        {"w": "Naughty List", "t": ["Santa", "Bad", "Nice", "Checking Twice", "Kids"], "c": "X"},
        {"w": "Christmas Tree", "t": ["Pine", "Decorate", "Ornaments", "Lights", "Star"], "c": "X"},
        {"w": "Toys", "t": ["Kids", "Play", "Gifts", "Doll", "Store"], "c": "X"},
        {"w": "Mittens", "t": ["Gloves", "Hands", "Warm", "Thumb", "Knit"], "c": "X"},
        {"w": "Printer", "t": ["Paper", "Ink", "Jam", "Toner", "Copy"], "c": "I"},
        {"w": "Debug", "t": ["Fix", "Code", "Error", "Find", "Developer"], "c": "I"},
        {"w": "Cloud", "t": ["Storage", "Online", "AWS", "Azure", "Remote"], "c": "I"},
        {"w": "Wrapping Paper", "t": ["Gift", "Tape", "Tear", "Scissors", "Present"], "c": "X"},
        {"w": "Chimney", "t": ["Santa", "Smoke", "Roof", "Fireplace", "Brick"], "c": "X"}
    ],
    [
        {"w": "Bluetooth", "t": ["Wireless", "Headphones", "Pair", "Devices", "Speaker"], "c": "I"},
        {"w": "Santa's Workshop", "t": ["Elves", "Toys", "Build", "Factory", "Pole"], "c": "X"},
        {"w": "Reboot", "t": ["Restart", "Turn Off", "Power", "Computer", "Again"], "c": "I"},
        {"w": "Cinnamon", "t": ["Spice", "Stick", "Roll", "Brown", "Apple"], "c": "X"},
        {"w": "Fireplace", "t": ["Fire", "Hearth", "Warm", "Logs", "Mantel"], "c": "X"},
        {"w": "Santa Hat", "t": ["Red", "White", "Head", "Pom-pom", "Cap"], "c": "X"},
        {"w": "Password", "t": ["Login", "Secret", "Characters", "Forgot", "Reset"], "c": "I"},
        {"w": "Online Shopping", "t": ["Cart", "Checkout", "Amazon", "Click", "Buy"], "c": "X"},
        {"w": "Bells", "t": ["Ring", "Jingle", "Sound", "Ding", "Silver"], "c": "X"},
        {"w": "VPN", "t": ["Private", "Tunnel", "Remote", "Connect", "Network"], "c": "I"},
        {"w": "Hard Drive", "t": ["Storage", "Disk", "Computer", "Spinning", "SSD"], "c": "I"},
        {"w": "Database", "t": ["Tables", "SQL", "Records", "Query", "Rows"], "c": "I"},
        {"w": "Blizzard", "t": ["Storm", "Snow", "Wind", "Whiteout", "Heavy"], "c": "X"},
        {"w": "Yule Log", "t": ["Cake", "Chocolate", "Fire", "Roll", "Dessert"], "c": "X"},
        {"w": "Attachment", "t": ["Email", "Paperclip", "File", "Send", "Document"], "c": "I"},
        {"w": "Cyber Monday", "t": ["Shopping", "Deals", "Online", "Sale", "Thanksgiving"], "c": "X"},
        {"w": "Carolers", "t": ["Sing", "Door", "Neighborhood", "Songs", "Group"], "c": "X"},
        {"w": "Linux", "t": ["Penguin", "Open Source", "Operating System", "Ubuntu", "Command"], "c": "I"},
        {"w": "Remote Desktop", "t": ["Access", "Screen", "Control", "RDP", "Another Computer"], "c": "I"},
        {"w": "Artificial Intelligence", "t": ["Robot", "Chatbot", "Machine", "Learning", "ChatGPT"], "c": "I"}
    ],
    [
        {"w": "Christmas Lights", "t": ["Twinkle", "Strand", "Plug", "Tree", "Colorful"], "c": "X"},
        {"w": "Polar Express", "t": ["Train", "Movie", "Tom Hanks", "Hot Chocolate", "Ticket"], "c": "X"},
        {"w": "Holiday Bonus", "t": ["Work", "Money", "Year End", "Extra", "Boss"], "c": "X"},
        {"w": "Advent Calendar", "t": ["Chocolate", "Countdown", "Days", "December", "Door"], "c": "X"},
        {"w": "QR Code", "t": ["Scan", "Square", "Phone", "Black", "Menu"], "c": "I"},
        {"w": "Mistletoe", "t": ["Kiss", "Plant", "Hang", "Doorway", "Berries"], "c": "X"},
        {"w": "New Year's Eve", "t": ["Midnight", "Countdown", "Champagne", "Resolutions", "Ball Drop"], "c": "X"},
        {"w": "Motherboard", "t": ["Computer", "Circuit", "CPU", "Chips", "Main"], "c": "I"},
        {"w": "Cranberry", "t": ["Sauce", "Red", "Tart", "Juice", "Turkey"], "c": "X"},
        {"w": "Webcam", "t": ["Camera", "Video", "Face", "Meeting", "Laptop"], "c": "I"},
        {"w": "Blockchain", "t": ["Bitcoin", "Crypto", "Ledger", "Decentralized", "NFT"], "c": "I"},
        {"w": "Icicle", "t": ["Frozen", "Drip", "Roof", "Pointy", "Hanging"], "c": "X"},
        {"w": "Wi-Fi", "t": ["Wireless", "Internet", "Password", "Router", "Signal"], "c": "I"},
        {"w": "Trojan Horse", "t": ["Virus", "Greek", "Malware", "Hidden", "Wooden"], "c": "I"},
        {"w": "Snowman", "t": ["Carrot", "Snow", "Frosty", "Build", "Coal"], "c": "X"},
        {"w": "Emoji", "t": ["Smiley", "Text", "Face", "Icon", "Yellow"], "c": "I"},
        {"w": "Backup", "t": ["Copy", "Restore", "Disaster", "Save", "Recovery"], "c": "I"},
        {"w": "Teddy Bear", "t": ["Stuffed", "Toy", "Fuzzy", "Cuddle", "Paddington"], "c": "X"},
        {"w": "Encryption", "t": ["Scramble", "Key", "Secure", "Decode", "Cipher"], "c": "I"},
        {"w": "Out of Office", "t": ["Email", "Vacation", "Auto-Reply", "Holiday", "Away"], "c": "I"}
    ],
    [
        {"w": "Cybersecurity", "t": ["Hackers", "Protect", "Attack", "Digital", "Defense"], "c": "I"},
        {"w": "Reindeer", "t": ["Rudolph", "Sleigh", "Antlers", "Flying", "Santa"], "c": "X"},
        {"w": "Bandwidth", "t": ["Speed", "Internet", "Capacity", "Data", "Network"], "c": "I"},
        {"w": "Update", "t": ["Patch", "Version", "Install", "Restart", "Download"], "c": "I"},
        {"w": "Holiday Party", "t": ["Office", "Dance", "Drinks", "Food", "Celebration"], "c": "X"},
        {"w": "Sleigh", "t": ["Santa", "Ride", "Reindeer", "Snow", "Runners"], "c": "X"},
        {"w": "2FA", "t": ["Code", "Login", "Security", "Phone", "Text"], "c": "I"},
        {"w": "Grinch", "t": ["Green", "Stole", "Whoville", "Heart", "Dr. Seuss"], "c": "X"},
        {"w": "Gingerbread", "t": ["Cookie", "House", "Man", "Bake", "Spicy"], "c": "X"},
        {"w": "Hacker", "t": ["Break In", "Security", "Computer", "Steal", "Hoodie"], "c": "I"},
        {"w": "Secret Santa", "t": ["Exchange", "Draw", "Names", "Office", "Anonymous"], "c": "X"},
        {"w": "CAPTCHA", "t": ["Robot", "Human", "Traffic Lights", "Prove", "Squares"], "c": "I"},
        {"w": "Angel", "t": ["Wings", "Halo", "Heaven", "Harp", "White"], "c": "X"},
        {"w": "Monitor", "t": ["Screen", "Display", "Desk", "Pixels", "Dual"], "c": "I"},
        {"w": "Software", "t": ["Hardware", "Program", "App", "Install", "Code"], "c": "I"},
        {"w": "Apple Cider", "t": ["Drink", "Spiced", "Orchard", "Warm", "Juice"], "c": "X"},
        {"w": "Boxing Day", "t": ["Next", "December 26", "Sales", "Britain", "Leftovers"], "c": "X"},
        {"w": "Phishing", "t": ["Email", "Scam", "Fake", "Click", "Link"], "c": "I"},
        {"w": "Server", "t": ["Rack", "Host", "Data Center", "Hardware", "Client"], "c": "I"},
        {"w": "Marshmallow", "t": ["Fluffy", "Roast", "S'mores", "Sweet", "Puffy"], "c": "X"}
    ],
    [
        {"w": "Snow Globe", "t": ["Shake", "Glass", "Water", "Miniature", "Winter"], "c": "X"},
        {"w": "USB Drive", "t": ["Flash", "Port", "Storage", "Stick", "Plug"], "c": "I"},
        {"w": "Administrator", "t": ["Rights", "Permissions", "Access", "Manage", "System"], "c": "I"},
        {"w": "Candy Cane", "t": ["Striped", "Peppermint", "Sweet", "Hook", "Red"], "c": "X"},
        {"w": "Scrooge", "t": ["Dickens", "Miser", "Humbug", "Ghosts", "Cheap"], "c": "X"},
        {"w": "Keyboard", "t": ["Keys", "Type", "QWERTY", "Letters", "Spacebar"], "c": "I"},
        {"w": "Hot Chocolate", "t": ["Cocoa", "Marshmallows", "Warm", "Mug", "Drink"], "c": "X"},
        {"w": "Sled", "t": ["Hill", "Snow", "Slide", "Ride", "Winter"], "c": "X"},
        {"w": "Hardware", "t": ["Physical", "Computer", "Parts", "Software", "Components"], "c": "I"},
        {"w": "Pull Request", "t": ["Git", "Code", "Review", "Merge", "Branch"], "c": "I"},
        {"w": "Snowflake", "t": ["Winter", "Frozen", "Unique", "Falls", "Ice"], "c": "X"},
        {"w": "Upload", "t": ["Send", "File", "Internet", "Download", "Cloud"], "c": "I"},
        {"w": "Sugar Cookie", "t": ["Cutter", "Frosting", "Bake", "Sprinkles", "Dough"], "c": "X"},
        {"w": "Rudolph", "t": ["Red Nose", "Reindeer", "Glow", "Misfit", "Foggy"], "c": "X"},
        {"w": "Meme", "t": ["Funny", "Image", "Internet", "Viral", "Joke"], "c": "I"},
        {"w": "Muted", "t": ["Microphone", "Unmute", "Silent", "Meeting", "Hear"], "c": "I"},
        {"w": "Sleep Mode", "t": ["Computer", "Idle", "Screen", "Wake", "Power"], "c": "I"},
        {"w": "Eggnog", "t": ["Drink", "Creamy", "Nutmeg", "Rum", "Cup"], "c": "X"},
        {"w": "Elf", "t": ["Santa", "Pointy", "Workshop", "Helper", "Toys"], "c": "X"},
        {"w": "Machine Learning", "t": ["AI", "Training", "Data", "Model", "Algorithm"], "c": "I"}
    ],
    [
        {"w": "Dark Web", "t": ["Hidden", "Illegal", "Internet", "Tor", "Anonymous"], "c": "I"},
        {"w": "Browser", "t": ["Chrome", "Internet", "Tabs", "Firefox", "Web"], "c": "I"},
        {"w": "Screenshot", "t": ["Capture", "Image", "Snip", "Picture", "Save"], "c": "I"},
        {"w": "Poinsettia", "t": ["Plant", "Red", "Flower", "Leaves", "Mexico"], "c": "X"},
        {"w": "Delivery Drone", "t": ["Package", "Amazon", "Fly", "Propeller", "Mail"], "c": "I"},
        {"w": "Scarf", "t": ["Neck", "Wool", "Wrap", "Cold", "Knit"], "c": "X"},
        {"w": "Santa Tracker", "t": ["NORAD", "Map", "GPS", "Follow", "Location"], "c": "X"},
        {"w": "Ransomware", "t": ["Encrypt", "Pay", "Bitcoin", "Attack", "Files"], "c": "I"},
        {"w": "Jingle Bells", "t": ["Song", "Sleigh", "Ring", "Dashing", "Carol"], "c": "X"},
        {"w": "Blue Screen of Death", "t": ["Windows", "Crash", "Error", "Fatal", "Restart"], "c": "I"},
        {"w": "Christmas Card", "t": ["Mail", "Greeting", "Family", "Photo", "Send"], "c": "X"},
        {"w": "Bug", "t": ["Code", "Fix", "Error", "Insect", "Software"], "c": "I"},
        {"w": "Tree Topper", "t": ["Star", "Angel", "Top", "Decoration", "Highest"], "c": "X"},
        {"w": "Elf on the Shelf", "t": ["Naughty", "Watching", "Spy", "Doll", "Moves"], "c": "X"},
        {"w": "Ugly Sweater", "t": ["Knit", "Holiday", "Tacky", "Wool", "Party"], "c": "X"},
        {"w": "API", "t": ["Interface", "Application", "Developers", "Connect", "Request"], "c": "I"},
        {"w": "Inbox", "t": ["Email", "Messages", "Unread", "Outlook", "Folder"], "c": "I"},
        {"w": "North Pole", "t": ["Santa", "Arctic", "Elves", "Cold", "Workshop"], "c": "X"},
        {"w": "IP Address", "t": ["Number", "Network", "Dots", "Unique", "Internet"], "c": "I"},
        {"w": "Snowball Fight", "t": ["Throw", "Winter", "Cold", "Team", "Hit"], "c": "X"}
    ],
    [
        {"w": "Open Source", "t": ["Free", "Code", "Linux", "Community", "GitHub"], "c": "I"},
        {"w": "Virus", "t": ["Malware", "Antivirus", "Infect", "Computer", "Sick"], "c": "I"},
        {"w": "Windows", "t": ["Microsoft", "Operating System", "Bill Gates", "Glass", "Start Menu"], "c": "I"},
        {"w": "Latency", "t": ["Lag", "Delay", "Ping", "Slow", "Network"], "c": "I"},
        {"w": "Algorithm", "t": ["Steps", "Math", "Formula", "Process", "Sort"], "c": "I"},
        {"w": "Christmas Eve", "t": ["Night", "Twenty-fourth", "Before", "Santa", "Presents"], "c": "X"},
        {"w": "Santa Claus", "t": ["Red", "Sleigh", "Beard", "North Pole", "Ho"], "c": "X"},
        {"w": "Firewall", "t": ["Network", "Security", "Block", "Traffic", "Burn"], "c": "I"},
        {"w": "Ornament", "t": ["Hang", "Bauble", "Tree", "Glass", "Decoration"], "c": "X"},
        {"w": "Download", "t": ["Internet", "File", "Save", "Upload", "Get"], "c": "I"},
        {"w": "White Elephant", "t": ["Steal", "Swap", "Party", "Gifts", "Unwrap"], "c": "X"},
        {"w": "Christmas Dinner", "t": ["Ham", "Turkey", "Feast", "Table", "Family"], "c": "X"},
        {"w": "Code Freeze", "t": ["Deployment", "Year End", "Changes", "Release", "Stop"], "c": "I"},
        {"w": "Ice Skating", "t": ["Rink", "Blades", "Glide", "Frozen", "Hockey"], "c": "X"},
        {"w": "Toy Train", "t": ["Track", "Choo-Choo", "Locomotive", "Model", "Circle"], "c": "X"},
        {"w": "Fruitcake", "t": ["Dense", "Dessert", "Raisins", "Regift", "Loaf"], "c": "X"},
        {"w": "Ctrl Alt Delete", "t": ["Keys", "Keyboard", "Task Manager", "Freeze", "Press"], "c": "I"},
        {"w": "Wreath", "t": ["Door", "Circle", "Holly", "Hang", "Evergreen"], "c": "X"},
        {"w": "Router", "t": ["Wi-Fi", "Network", "Internet", "Blinking", "Modem"], "c": "I"},
        {"w": "Presents", "t": ["Wrapped", "Gifts", "Open", "Tree", "Surprise"], "c": "X"}
    ],
    [
        {"w": "Ethernet", "t": ["Cable", "Wired", "Network", "Port", "Plug"], "c": "I"},
        {"w": "Stuffing", "t": ["Turkey", "Bread", "Dinner", "Fill", "Sage"], "c": "X"},
        {"w": "Holly", "t": ["Berries", "Red", "Green", "Prickly", "Wreath"], "c": "X"},
        {"w": "Chestnuts", "t": ["Roasting", "Open Fire", "Nut", "Brown", "Song"], "c": "X"},
        {"w": "Peppermint", "t": ["Candy", "Cane", "Fresh", "Breath", "Swirl"], "c": "X"},
        {"w": "Gift Card", "t": ["Plastic", "Balance", "Store", "Redeem", "Last-minute"], "c": "X"},
        {"w": "Cache", "t": ["Clear", "Memory", "Browser", "Temporary", "Stored"], "c": "I"},
        {"w": "Patch", "t": ["Update", "Fix", "Security", "Vulnerability", "Install"], "c": "I"},
        {"w": "Ribbon", "t": ["Gift", "Bow", "Tie", "Wrap", "Silk"], "c": "X"},
        {"w": "CPU", "t": ["Processor", "Brain", "Chip", "Computer", "Speed"], "c": "I"},
        {"w": "Bookmark", "t": ["Browser", "Save", "Favorites", "Page", "Link"], "c": "I"},
        {"w": "Candle", "t": ["Wax", "Flame", "Wick", "Light", "Scented"], "c": "X"},
        {"w": "Pop-up", "t": ["Ad", "Window", "Annoying", "Browser", "Close"], "c": "I"},
        {"w": "Spam", "t": ["Junk", "Email", "Unwanted", "Inbox", "Filter"], "c": "I"},
        {"w": "Data Breach", "t": ["Hack", "Stolen", "Leak", "Security", "Customers"], "c": "I"},
        {"w": "Home Alone", "t": ["Movie", "Kevin", "Burglars", "Culkin", "Traps"], "c": "X"},
        {"w": "RAM", "t": ["Memory", "Gigabytes", "Computer", "Temporary", "Upgrade"], "c": "I"},
        {"w": "Tinsel", "t": ["Shiny", "Sparkly", "Garland", "Tree", "Strands"], "c": "X"},
        {"w": "Help Desk", "t": ["Support", "Ticket", "Call", "Tech", "Assist"], "c": "I"},
        {"w": "Love Actually", "t": ["Movie", "Romantic", "British", "Hugh Grant", "Airport"], "c": "X"}
    ]
]


# ---------------------------------------------------------------------------
# GAME LOGIC (no Streamlit calls in here, so it is easy to test)
# ---------------------------------------------------------------------------
@dataclass
class Settings:
    round_secs: int = 60
    rounds: int = 8
    skips: int = 3
    taboo_penalty: int = 1   # points the clue-giver loses for saying a taboo word
    giver_bonus: int = 1     # points the clue-giver earns per correct guess


class Game:
    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        with self.lock:
            self.game_id = uuid.uuid4().hex
            self.phase = "setup"  # setup | ready | playing | round_over | final
            self.settings = Settings()
            self.players = []
            self.scores = {}
            self.round_no = 0
            self.giver = None
            self.given = []       # players who have already been clue-giver
            self.pin = ""
            self.pin_seen = False
            self.round_end = 0.0
            self.card = None
            self.used = set()
            self.skips_left = 0
            self.round_correct = 0
            self.round_taboos = 0
            self.history = []     # one summary dict per finished round
            self.log = []         # newest first: (timestamp, message)
            self.undo_stack = []

    # ----- helpers -----
    def _event(self, msg):
        self.log.insert(0, (time.time(), msg))
        del self.log[40:]

    def _draw(self):
        """Next unused card: this round's sheet first, then any other sheet."""
        s = (self.round_no - 1) % len(SHEETS)
        order = [(s, i) for i in range(len(SHEETS[s]))]
        order += [(a, i) for a in range(len(SHEETS)) if a != s
                  for i in range(len(SHEETS[a]))]
        for cid in order:
            if cid not in self.used:
                self.used.add(cid)
                self.card = dict(SHEETS[cid[0]][cid[1]])
                return
        self.used = set()  # deck exhausted: start over
        self._draw()

    def _snapshot(self):
        self.undo_stack.append(dict(
            scores=dict(self.scores), card=self.card, skips=self.skips_left,
            correct=self.round_correct, taboos=self.round_taboos,
            log=list(self.log)))

    def _finish_round(self, msg):
        self.phase = "round_over"
        self.card = None
        self.history.append(dict(round=self.round_no, giver=self.giver,
                                 correct=self.round_correct, taboos=self.round_taboos))
        self._event(msg)

    # ----- queries -----
    def tick(self):
        """Call on every refresh: ends the round when the clock runs out."""
        with self.lock:
            if self.phase == "playing" and time.time() >= self.round_end:
                self._finish_round("⏰ Time's up!")

    def remaining(self):
        return max(0.0, self.round_end - time.time()) if self.phase == "playing" else 0.0

    def eligible(self):
        pool = [p for p in self.players if p not in self.given]
        return sorted(pool or self.players, key=str.lower)

    def leaderboard(self):
        """List of (rank, name, score). Ties share a rank."""
        rows = sorted(self.scores.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        return [(1 + sum(1 for _, s2 in rows if s2 > s), n, s) for n, s in rows]

    # ----- actions -----
    def start_game(self, names, settings):
        seen, players = set(), []
        for n in names:
            n = n.strip()
            if n and n.lower() not in seen:
                seen.add(n.lower())
                players.append(n)
        if len(players) < 2:
            return "Add at least 2 players (one name per line)."
        with self.lock:
            self.reset()
            self.settings = settings
            self.players = players
            self.scores = {p: 0 for p in players}
            self.round_no = 1
            self.phase = "ready"
        return None

    def pick_giver(self, name=None):
        with self.lock:
            if self.phase != "ready":
                return
            if self.given and all(p in self.given for p in self.players):
                self.given = []
            pool = [p for p in self.players if p not in self.given]
            self.giver = name or random.choice(pool)
            self.pin = f"{random.randint(0, 9999):04d}"
            self.pin_seen = False

    def clear_giver(self):
        with self.lock:
            if self.phase == "ready":
                self.giver, self.pin, self.pin_seen = None, "", False

    def start_round(self):
        with self.lock:
            if self.phase != "ready" or not self.giver:
                return
            self.phase = "playing"
            self.round_end = time.time() + self.settings.round_secs
            self.skips_left = self.settings.skips
            self.round_correct = self.round_taboos = 0
            self.undo_stack = []
            if self.giver not in self.given:
                self.given.append(self.giver)
            self._event(f"🎤 {self.giver} is giving clues!")
            self._draw()

    def _live(self):
        self.tick()
        return self.phase == "playing"

    def correct(self, guesser):
        with self.lock:
            if not self._live() or guesser == self.giver or guesser not in self.scores:
                return
            self._snapshot()
            word = self.card["w"]
            bonus = self.settings.giver_bonus
            self.scores[guesser] += 1
            self.scores[self.giver] += bonus
            self.round_correct += 1
            self._event(f"🎉 {guesser} guessed “{word}”! (+1 {guesser}, +{bonus} {self.giver})")
            self._draw()

    def taboo(self):
        with self.lock:
            if not self._live():
                return
            self._snapshot()
            pen = self.settings.taboo_penalty
            self.scores[self.giver] -= pen
            self.round_taboos += 1
            self._event(f"🚫 TABOO! {self.giver} said a forbidden word (−{pen})")
            self._draw()

    def skip(self):
        with self.lock:
            if not self._live() or self.skips_left <= 0:
                return
            self._snapshot()
            self.skips_left -= 1
            self._event("⏭ Card skipped")
            self._draw()

    def undo(self):
        with self.lock:
            if self.phase != "playing" or not self.undo_stack:
                return
            snap = self.undo_stack.pop()
            self.scores, self.card = snap["scores"], snap["card"]
            self.skips_left = snap["skips"]
            self.round_correct, self.round_taboos = snap["correct"], snap["taboos"]
            self.log = snap["log"]
            self._event("↩ Last action undone")

    def end_round(self):
        with self.lock:
            if self.phase == "playing":
                self._finish_round("⏹ Round ended early")

    def next_round(self):
        with self.lock:
            if self.phase != "round_over":
                return
            if self.round_no >= self.settings.rounds:
                self.phase = "final"
            else:
                self.round_no += 1
                self.phase = "ready"
                self.giver, self.pin, self.pin_seen = None, "", False

    def finish_game(self):
        with self.lock:
            if self.phase in ("ready", "round_over"):
                self.phase = "final"

    def adjust(self, player, delta):
        with self.lock:
            if player in self.scores:
                self.scores[player] += delta
                self._event(f"✏️ Host adjusted {player} by {delta:+d}")


@st.cache_resource
def get_game():
    """ONE Game per server process, shared by every browser session."""
    return Game()


# ---------------------------------------------------------------------------
# SMALL UI HELPERS
# ---------------------------------------------------------------------------
CSS = """
<style>
.block-container {padding-top: 1.5rem;}
.tb-timer {text-align:center; font-weight:800; line-height:1; font-variant-numeric: tabular-nums;}
.tb-card {border:3px solid rgba(128,128,128,.55); border-radius:1rem; padding:1rem 1.2rem;
          text-align:center; max-width:560px; margin:0 auto;}
.tb-card .cw {font-size:clamp(1.8rem,5vw,2.8rem); font-weight:800; color:#d62839;
              border-bottom:4px solid currentColor; padding-bottom:.4rem; margin-bottom:.6rem;}
.tb-card .tw {font-size:clamp(1.2rem,3.5vw,1.8rem); letter-spacing:.08em; padding:.15rem 0;}
.tb-card .cat {font-size:.8rem; opacity:.7;}
.tb-sb .row {position:relative; display:flex; gap:.7rem; align-items:center; padding:.35rem .7rem;
             margin:.22rem 0; border-radius:.5rem; overflow:hidden; background:rgba(128,128,128,.12);}
.tb-sb .bar {position:absolute; left:0; top:0; bottom:0; background:rgba(214,40,57,.28);}
.tb-sb .rk {position:relative; width:2rem; text-align:center;}
.tb-sb .nm {position:relative; flex:1; font-weight:600;}
.tb-sb .sc {position:relative; font-weight:800;}
.tb-big {text-align:center; font-size:clamp(1.6rem,4vw,3rem); font-weight:800;}
.tb-event {text-align:center; font-size:clamp(1.1rem,2.5vw,1.8rem); padding:.5rem;
           border-radius:.7rem; background:rgba(128,128,128,.12); margin-top:1rem;}
</style>
"""

HIDE_CHROME = """
<style>
header[data-testid="stHeader"], footer, [data-testid="stSidebar"],
[data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"] {display:none !important;}
</style>
"""


def esc(x):
    return _html.escape(str(x))


def timer_html(secs, size="8rem"):
    s = int(math.ceil(secs))
    color = "#d62839" if s <= 10 else "inherit"
    return (f"<div class='tb-timer' style='font-size:{size};color:{color}'>"
            f"{s // 60}:{s % 60:02d}</div>")


def card_html(card):
    words = "".join(f"<div class='tw'>{esc(t.upper())}</div>" for t in card["t"])
    cat = "🎄 Christmas" if card.get("c") == "X" else "💻 IT"
    return (f"<div class='tb-card'><div class='cat'>{cat}</div>"
            f"<div class='cw'>{esc(card['w'].upper())}</div>{words}</div>")


def scoreboard_html(game, limit=None):
    rows = game.leaderboard()
    top = max([s for _, _, s in rows] + [1])
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    out = ["<div class='tb-sb'>"]
    for rank, name, score in rows[:limit]:
        pct = max(0, score) / top * 100
        out.append(f"<div class='row'><div class='bar' style='width:{pct:.0f}%'></div>"
                   f"<span class='rk'>{medals.get(rank, rank)}</span>"
                   f"<span class='nm'>{esc(name)}</span><span class='sc'>{score}</span></div>")
    if limit and len(rows) > limit:
        out.append(f"<div style='text-align:center;opacity:.6'>+{len(rows) - limit} more</div>")
    out.append("</div>")
    return "".join(out)


def latest_event_html(game, max_age=12):
    if game.log and time.time() - game.log[0][0] < max_age:
        return f"<div class='tb-event'>{esc(game.log[0][1])}</div>"
    return ""


def base_url():
    try:
        h = st.context.headers
        if h.get("Host"):
            return f"{h.get('X-Forwarded-Proto', 'http')}://{h['Host']}"
    except Exception:
        pass
    return "http://localhost:8501"


def host_pin():
    pin = os.environ.get("TABOO_HOST_PIN")
    if pin:
        return pin
    try:
        return st.secrets.get("TABOO_HOST_PIN")
    except Exception:
        return None


def final_summary(game):
    """Return (winner groups, best clue-givers) for the end screen."""
    groups = {}
    for rank, name, score in game.leaderboard():
        groups.setdefault(rank, []).append((name, score))
    best = []
    if game.history:
        top = max(h["correct"] for h in game.history)
        if top > 0:
            best = [h["giver"] for h in game.history if h["correct"] == top]
    return groups, best, (max((h["correct"] for h in game.history), default=0))


def render_final(game, big=True):
    groups, best, best_n = final_summary(game)
    medals = ["🥇", "🥈", "🥉"]
    for i, rank in enumerate(sorted(groups)[:3]):
        names = ", ".join(n for n, _ in groups[rank])
        score = groups[rank][0][1]
        title = "WINNER" if i == 0 else ("2nd place" if i == 1 else "3rd place")
        if i == 0 and len(groups[rank]) > 1:
            title = "TIE FOR FIRST: sudden-death card!"
        st.markdown(f"<div class='tb-big'>{medals[i]} {title}<br>{esc(names)} ({score} pts)</div>",
                    unsafe_allow_html=True)
    if best:
        st.markdown(f"<div class='tb-event'>🎤 Best clue-giver: {esc(', '.join(best))} "
                    f"({best_n} correct in one round)</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# DISPLAY VIEW (the one you screen-share)
# ---------------------------------------------------------------------------
@st.fragment(run_every=1)
def display_body(game):
    game.tick()
    left, right = st.columns([3, 2], gap="large")
    s = game.settings
    with left:
        if game.phase == "setup":
            st.markdown("<div class='tb-big'>🎄💻 VIRTUAL TABOO<br>Starting soon…</div>",
                        unsafe_allow_html=True)
        elif game.phase == "final":
            if st.session_state.get("snowed") != game.game_id:
                st.snow()
                st.session_state["snowed"] = game.game_id
            st.markdown("<div class='tb-big'>🏁 FINAL RESULTS</div>", unsafe_allow_html=True)
            render_final(game)
        else:
            st.markdown(f"<div class='tb-big'>Round {game.round_no} of {s.rounds}</div>",
                        unsafe_allow_html=True)
            if game.phase == "ready":
                msg = (f"🎤 {esc(game.giver)} is up next!" if game.giver
                       else "Choosing the next clue-giver…")
                st.markdown(f"<div class='tb-big' style='margin-top:3rem'>{msg}</div>",
                            unsafe_allow_html=True)
            elif game.phase == "playing":
                st.markdown(timer_html(game.remaining()), unsafe_allow_html=True)
                st.progress(min(1.0, game.remaining() / s.round_secs))
                st.markdown(f"<div class='tb-big'>🎤 {esc(game.giver)} is giving clues<br>"
                            f"<span style='font-size:60%;opacity:.7'>Type your guesses in the chat!</span></div>",
                            unsafe_allow_html=True)
            elif game.phase == "round_over":
                h = game.history[-1]
                st.markdown(f"<div class='tb-big' style='margin-top:2rem'>⏰ TIME!<br>"
                            f"{esc(h['giver'])}: {h['correct']} correct, {h['taboos']} taboo</div>",
                            unsafe_allow_html=True)
            st.markdown(latest_event_html(game), unsafe_allow_html=True)
    with right:
        if game.players:
            st.markdown("### 🏆 Leaderboard")
            st.markdown(scoreboard_html(game, limit=12), unsafe_allow_html=True)


def display_view(game):
    st.markdown(HIDE_CHROME, unsafe_allow_html=True)
    display_body(game)


# ---------------------------------------------------------------------------
# CLUE-GIVER VIEW (private, PIN protected)
# ---------------------------------------------------------------------------
def clue_view(game):
    st.markdown(HIDE_CHROME, unsafe_allow_html=True)
    st.title("🎤 Clue-giver")
    if st.session_state.get("clue_pin") != game.pin or not game.pin:
        st.session_state.pop("clue_pin", None)
        if not game.pin:
            st.info("The host hasn't picked a clue-giver yet. Refresh this page in a moment.")
            st.stop()
        entered = st.text_input("Enter the 4-digit PIN the host sent you", max_chars=4)
        if entered == game.pin:
            st.session_state["clue_pin"] = entered
            st.rerun()
        elif entered:
            st.error("That PIN doesn't match.")
        st.stop()
    clue_body(game)


@st.fragment(run_every=1)
def clue_body(game):
    if st.session_state.get("clue_pin") != game.pin:  # host re-picked the giver
        st.rerun()
    game.pin_seen = True
    game.tick()
    if game.phase == "ready":
        st.markdown(f"<div class='tb-big'>You're up, {esc(game.giver)}!<br>"
                    f"<span style='font-size:60%'>Waiting for the host to start the clock…</span></div>",
                    unsafe_allow_html=True)
    elif game.phase == "playing" and game.card:
        st.markdown(timer_html(game.remaining(), "5rem"), unsafe_allow_html=True)
        st.markdown(card_html(game.card), unsafe_allow_html=True)
        st.write("")
        st.button(f"⏭ Skip this card ({game.skips_left} left)", on_click=game.skip,
                  disabled=game.skips_left <= 0, use_container_width=True)
        st.caption("Don't say the word or any word under it. The host will buzz you!")
    elif game.phase == "round_over":
        h = game.history[-1]
        st.markdown(f"<div class='tb-big'>⏰ Time!<br>{h['correct']} correct, {h['taboos']} taboo</div>",
                    unsafe_allow_html=True)
    else:
        st.markdown("<div class='tb-big'>Thanks for playing! 🎄</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# HOST CONSOLE
# ---------------------------------------------------------------------------
def _on_guess(game):
    name = st.session_state.get("guesser")
    if name:
        game.correct(name)
        st.session_state["guesser"] = None


def _on_manual(game):
    name = st.session_state.get("manual_giver")
    if name:
        game.pick_giver(name)
        st.session_state["manual_giver"] = None


@st.fragment(run_every=1)
def host_timer(game):
    game.tick()
    if game.phase != "playing":
        st.rerun()  # full-app rerun: switch to the "round over" screen
    st.markdown(timer_html(game.remaining(), "6rem"), unsafe_allow_html=True)
    st.progress(min(1.0, game.remaining() / game.settings.round_secs))


@st.fragment(run_every=2)
def giver_status(game):
    st.caption("✅ Clue-giver is connected" if game.pin_seen
               else "⏳ Waiting for them to open the link…")


def ui_setup(game):
    st.subheader("1. Players")
    names = st.text_area("One name per line (paste the Teams roster)", height=260,
                         placeholder="Alex Rivera\nSam Patel\n…")
    st.subheader("2. Rules")
    c = st.columns(5)
    secs = c[0].number_input("Round length (sec)", 20, 300, 60, 5)
    rounds = c[1].number_input("Rounds", 1, 8, 8)
    skips = c[2].number_input("Skips per round", 0, 10, 3)
    pen = c[3].number_input("Taboo penalty", 0, 5, 1)
    bonus = c[4].number_input("Clue-giver pts per correct", 0, 5, 1)
    st.caption("Guesser: +1 per correct answer. Round N uses card sheet N.")
    if st.button("🎄 Start game", type="primary"):
        err = game.start_game(names.splitlines(),
                              Settings(int(secs), int(rounds), int(skips), int(pen), int(bonus)))
        if err:
            st.error(err)
        else:
            st.rerun()


def ui_ready(game):
    st.header(f"Round {game.round_no} of {game.settings.rounds}")
    if game.giver is None:
        st.button("🎲 Pick a random clue-giver", type="primary", on_click=game.pick_giver)
        st.selectbox("…or choose someone", game.eligible(), index=None, key="manual_giver",
                     placeholder="Pick a name", on_change=_on_manual, args=(game,))
        return
    st.subheader(f"🎤 Clue-giver: {game.giver}")
    st.write("Send them this by Teams DM (use the copy button):")
    st.code(f"Hi {game.giver}, you're the clue-giver for round {game.round_no}!\n"
            f"Open {base_url()}/?view=clue and enter PIN {game.pin}", language=None)
    giver_status(game)
    c1, c2 = st.columns(2)
    c1.button("▶ START ROUND", type="primary", on_click=game.start_round,
              use_container_width=True)
    c2.button("🔄 Pick someone else", on_click=game.clear_giver, use_container_width=True)


def ui_playing(game):
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown(f"**Round {game.round_no}** | 🎤 **{game.giver}** | "
                    f"✅ {game.round_correct}  🚫 {game.round_taboos}")
        host_timer(game)
        players = sorted([p for p in game.players if p != game.giver], key=str.lower)
        st.selectbox("✅ Who guessed it? (type a name, press Enter)", players, index=None,
                     key="guesser", placeholder="Type a name…", on_change=_on_guess, args=(game,))
        b = st.columns(4)
        b[0].button("🚫 TABOO!", on_click=game.taboo, type="primary", use_container_width=True)
        b[1].button(f"⏭ Skip ({game.skips_left})", on_click=game.skip,
                    disabled=game.skips_left <= 0, use_container_width=True)
        b[2].button("↩ Undo", on_click=game.undo, disabled=not game.undo_stack,
                    use_container_width=True)
        b[3].button("⏹ End", on_click=game.end_round, use_container_width=True)
    with right:
        if game.card:
            st.markdown(card_html(game.card), unsafe_allow_html=True)
    for _, msg in game.log[:4]:
        st.caption(msg)


def ui_round_over(game):
    h = game.history[-1]
    st.header(f"⏰ Round {h['round']} over: {h['giver']}")
    c = st.columns(2)
    c[0].metric("Correct", h["correct"])
    c[1].metric("Taboo calls", h["taboos"])
    last = game.round_no >= game.settings.rounds
    st.button("🏁 Finish game" if last else "➡ Next round", type="primary",
              on_click=game.next_round)
    if not last:
        st.button("End game early", on_click=game.finish_game)


def ui_final(game):
    st.header("🏁 Final results")
    render_final(game)
    st.button("🔁 New game", on_click=game.reset)


def host_console(game):
    st.markdown(CSS, unsafe_allow_html=True)
    required = host_pin()
    if required and not st.session_state.get("host_ok"):
        entered = st.text_input("Host passcode", type="password")
        if entered == required:
            st.session_state["host_ok"] = True
            st.rerun()
        st.stop()

    game.tick()
    st.title("🎄💻 Virtual Taboo: Host Console")
    with st.sidebar:
        st.markdown("### Views")
        st.caption("Screen-share this one in Teams:")
        st.code(f"{base_url()}/?view=display", language=None)
        if game.players:
            st.markdown("### 🏆 Scores")
            st.markdown(scoreboard_html(game), unsafe_allow_html=True)
            with st.expander("✏️ Adjust a score"):
                who = st.selectbox("Player", sorted(game.players, key=str.lower), key="adj_player")
                c = st.columns(2)
                c[0].button("+1", on_click=game.adjust, args=(who, 1), use_container_width=True)
                c[1].button("−1", on_click=game.adjust, args=(who, -1), use_container_width=True)
            with st.expander("⚠️ Reset game"):
                if st.checkbox("Yes, wipe everything"):
                    st.button("Reset", on_click=game.reset)

    {"setup": ui_setup, "ready": ui_ready, "playing": ui_playing,
     "round_over": ui_round_over, "final": ui_final}[game.phase](game)


# ---------------------------------------------------------------------------
def main():
    view = st.query_params.get("view", "host")
    st.set_page_config(page_title="Virtual Taboo", page_icon="🎄", layout="wide",
                       initial_sidebar_state="expanded" if view == "host" else "collapsed")
    game = get_game()
    if view == "display":
        st.markdown(CSS, unsafe_allow_html=True)
        display_view(game)
    elif view == "clue":
        st.markdown(CSS, unsafe_allow_html=True)
        clue_view(game)
    else:
        host_console(game)


if __name__ == "__main__":
    main()

"""Static approximation vs original minimal variations on selected ACT examples."""
from markup import scan

# Boolean means the referenced naming pattern fails. These are hand-written
# structural analogues, not a full copy of the ACT tests or a browser run.
CASES = {
    "97a4e1": [
        ("pass1", False, "<button>Locate</button>"),
        ("pass2", False, '<input type="submit" value="Send">'),
        ("pass3", False, '<button aria-label="Dismiss"></button>'),
        ("fail1", True, "<button></button>"),
        ("fail2", True, '<button type="button" value="details"></button>'),
        ("out-of-tree", False, '<button style="display:none"></button>'),
    ],
    "e086e5": [
        ("pass1", False, "<label>Store <input></label>"),
        ("pass3", False, '<label for="m">Month</label><select id="m"></select>'),
        ("pass4", False, '<div id="q">Quote</div><textarea aria-labelledby="q"></textarea>'),
        ("pass5", False, '<input placeholder="Find products">'),
        ("fail2", True, "<input disabled>"),
        ("fail3", True, '<input aria-label=" " >'),
        ("fail4", True, '<div id="x"></div><select aria-labelledby="x"></select>'),
    ],
    "c487ae": [
        ("pass1", False, '<a href="/orders">Orders</a>'),
        ("image", False, '<a href="/news"><img title="News"></a>'),
        ("alternate", False, '<a href="/home"><img alt="Home"></a>'),
        ("no-text", True, '<a href="/map"></a>'),
    ],
}

if __name__ == "__main__":
    counts = {"hit": 0, "miss": 0, "extra": 0, "clear": 0}
    for rule, cases in CASES.items():
        for label, expected, html in cases:
            found = bool(scan(html))
            result = ("hit" if found else "miss") if expected else ("extra" if found else "clear")
            counts[result] += 1
            if expected != found:
                print(rule, label, result)
    print(counts)

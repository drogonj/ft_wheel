import os, json, random

def docker_secret(secret_name):
    secret_file = os.path.join("/run/secrets", secret_name)
    try:
        with open(secret_file, "r") as file:
            return file.read().strip()
    except FileNotFoundError:
        raise FileNotFoundError(f"Can't find '{secret_name}' in /run/secrets/.")
    except Exception as e:
        raise Exception(f"Can't read secret '{secret_name}': {e}")


def colors_are_similar(color1, color2):
    def hex_to_rgb(hex_color):
        return tuple(int(hex_color[i:i+2], 16) for i in (1, 3, 5))
    
    rgb1 = hex_to_rgb(color1)
    rgb2 = hex_to_rgb(color2)
    
    # Distance euclidienne entre les couleurs
    distance = sum((a - b) ** 2 for a, b in zip(rgb1, rgb2)) ** 0.5
    return distance < 100 



##
#
# Vibecoded functions for smart balancing of wheel sectors
#
##

# --- Smart scoring & balancing for wheel sectors ---
def _parse_points(text: str) -> int | None:
    try:
        text = (text or "").replace(" ", "")
        # patterns like +30Pts or -15Pts
        sign = 1
        if text.startswith("-"):
            sign = -1
        digits = "".join(ch for ch in text if ch.isdigit())
        if digits:
            return sign * int(digits)
    except Exception:
        pass
    return None


def _sector_score(sector: dict) -> int:
    """Evaluate sector desirability score.
    Higher is better, negatives are bad. Uses route/value primarily, falls back to color & text.
    """
    api = sector.get("api_route") or {}
    route = (api.get("route") or "").lower()
    value = api.get("value")
    text = sector.get("text") or sector.get("label") or ""
    color = (sector.get("color") or "").lower()

    # Strong route-based rules
    if route == "/tig" or "tig" in text.lower():
        return -100

    if route == "/wallet":
        try:
            v = int(value) if isinstance(value, int) else (_parse_points(str(value)) or 0)
        except Exception:
            v = 0
        return 120 + 4 * v  # very good

    if route == "/notify":
        return 110  # very good special

    if route == "/coalition":
        # coalition can be positive or negative
        pts = None
        if isinstance(value, int):
            pts = value
        else:
            pts = _parse_points(text)
        if pts is None:
            pts = 0
        return pts * 5  # scale so 30 -> 150, -20 -> -100

    # Fallback to known color semantics
    color_values = {
        # Very good (gold/yellow/blue specials)
        "#df8e1d": 140,  # gold/yellow
        "#179299": 120,  # teal/blue specials
        "#4776e6": 70,   # blue-violet
        "#8e54e9": 70,   # violet gradient tone
        "#b642f5": 70,   # violet
        # Good (greens)
        "#40a02b": 80,   # dark green
        "#a6d189": 60,   # light green
        # Bad (reds)
        "#ed8796": -40,  # light red
        "#e64553": -60,  # medium red
        "#d20f39": -100, # strong red (TIG)
    }
    if color in color_values:
        return color_values[color]

    # Fallback to text-based points
    pts = _parse_points(text)
    if pts is not None:
        return pts * 3

    return 10  # neutral slight positive by default


def _category(score: int) -> str:
    if score <= -50:
        return "very_bad"
    if score < 0:
        return "bad"
    if score < 60:
        return "neutral"
    if score < 110:
        return "good"
    return "very_good"


def _polarity(score: int) -> int:
    # -1 badish, 0 neutral, +1 goodish
    if score < 0:
        return -1
    if score >= 60:
        return 1
    return 0


def _best_slot(result: list[dict | None], target: dict, scores_cache: dict[str, int]) -> int | None:
    n = len(result)
    tgt_score = scores_cache[id(target)]
    tgt_pol = _polarity(tgt_score)

    def slot_penalty(idx: int) -> int:
        left = result[(idx - 1) % n]
        right = result[(idx + 1) % n]
        penalty = 0
        for neighbor in (left, right):
            if neighbor is None:
                continue
            s = scores_cache[id(neighbor)]
            pol = _polarity(s)
            if pol == tgt_pol == -1:
                penalty += 10  # avoid bad next to bad
            elif pol == tgt_pol == 1:
                penalty += 6   # avoid very good next to very good (keep spaced)
            elif pol == 0 or tgt_pol == 0:
                penalty += 1   # neutral adjacency is ok
            else:
                penalty += 0   # opposite is good (buffer)
            # avoid same labels touching
            if neighbor.get("label") == target.get("label"):
                penalty += 1000
        return penalty

    best_idx, best_pen = None, 1_000_000
    for i in range(n):
        if result[i] is not None:
            continue
        pen = slot_penalty(i)
        if pen < best_pen:
            best_pen = pen
            best_idx = i
    return best_idx


def _place_evenly(result: list[dict | None], items: list[dict]):
    n = len(result)
    if not items:
        return
    step = max(2, n // len(items))
    pos = 0
    for it in items:
        # find next free slot from pos
        tries = 0
        while result[pos] is not None and tries < n:
            pos = (pos + 1) % n
            tries += 1
        result[pos] = it
        pos = (pos + step) % n


def smart_balance_wheel(sectors: list[dict]) -> list[dict]:
    """Arrange sectors to avoid clustering of bad or very good prizes.
    Strategy: spread very bad, buffer with very good, then place bad/good by minimizing adjacency penalty, fill with neutral.
    """
    n = len(sectors)
    if n <= 2:
        return sectors[:]

    # compute scores & categories once
    scores = {id(s): _sector_score(s) for s in sectors}
    cats = {id(s): _category(scores[id(s)]) for s in sectors}

    very_bad = [s for s in sectors if cats[id(s)] == "very_bad"]
    bad = [s for s in sectors if cats[id(s)] == "bad"]
    neutral = [s for s in sectors if cats[id(s)] == "neutral"]
    good = [s for s in sectors if cats[id(s)] == "good"]
    very_good = [s for s in sectors if cats[id(s)] == "very_good"]

    random.shuffle(very_bad)
    random.shuffle(bad)
    random.shuffle(neutral)
    random.shuffle(good)
    random.shuffle(very_good)

    result: list[dict | None] = [None] * n

    # 1) place very bad evenly spaced
    _place_evenly(result, very_bad)

    # 2) place very good near bad as buffer
    for s in very_good:
        idx = _best_slot(result, s, scores)
        if idx is None:
            break
        result[idx] = s

    # 3) place bad with caution
    for s in bad:
        idx = _best_slot(result, s, scores)
        if idx is None:
            break
        result[idx] = s

    # 4) place good
    for s in good:
        idx = _best_slot(result, s, scores)
        if idx is None:
            break
        result[idx] = s

    # 5) fill remaining with neutral
    for s in neutral:
        # find first empty
        for i in range(n):
            if result[i] is None:
                result[i] = s
                break

    # if still holes (rare), fill with any leftovers
    leftovers = [s for s in sectors if s not in result]
    for s in leftovers:
        for i in range(n):
            if result[i] is None:
                result[i] = s
                break

    # Final pass: avoid identical labels adjacent by swapping
    for _ in range(5):
        changed = False
        for i in range(n):
            a, b = result[i], result[(i + 1) % n]
            if a and b and a.get("label") == b.get("label"):
                # find a j to swap with b that reduces conflict
                for j in range(n):
                    if j in (i, (i + 1) % n):
                        continue
                    # tentatively swap b with result[j]
                    result[(i + 1) % n], result[j] = result[j], result[(i + 1) % n]
                    # check improvement
                    ok = True
                    prev = result[(i) % n]
                    nxt = result[(i + 2) % n]
                    cond_prev = (
                        prev
                        and result[(i + 1) % n]
                        and prev.get("label") == result[(i + 1) % n].get("label")
                    )
                    cond_nxt = (
                        nxt
                        and result[(i + 1) % n]
                        and nxt.get("label") == result[(i + 1) % n].get("label")
                    )
                    if cond_prev or cond_nxt:
                        ok = False
                    if ok:
                        changed = True
                        break
                    # revert swap and try next j
                    result[(i + 1) % n], result[j] = result[j], result[(i + 1) % n]
        if not changed:
            break

    # ensure no None remains
    return [s for s in result if s is not None]


def init_jackpots(wheel_configs_dir, wheel_configs):
    for config in wheel_configs.keys():
        jackpots_file = os.path.join(wheel_configs_dir, f"jackpots_{config}.json")
        try:
            with open(jackpots_file, 'r') as json_file:
                jackpots_data = json.load(json_file)
        except FileNotFoundError:
            raise Exception(f"File \"jackpots_{config}.json\" not found in {wheel_configs_dir}")
        except json.JSONDecodeError:
            raise Exception(f"Syntax error in \"jackpots_{config}.json\"")
        except Exception as e:
            raise Exception(f"Error reading \"jackpots_{config}.json\": {e}")
        wheel_configs[config] = [
            {
                "color": value.get("color", None),
                "text": value.get("text", None),
                "label": key,
                "message": value.get("message", None),
                "api_route": value.get("api_route", None)
            }
            for key, value in jackpots_data['jackpots'].items()
            for _ in range(value.get("number", 1))
        ]

        # Use smart balance to arrange sectors by desirability while avoiding clustering
        n = len(wheel_configs[config])
        if n > 2:
            attempts = 0
            while attempts < 5:
                arranged = smart_balance_wheel(wheel_configs[config])
                # safety: avoid identical labels adjacent in ring
                has_adjacent_same_label = any(
                    arranged[i]['label'] == arranged[(i + 1) % n]['label']
                    for i in range(n)
                )
                if not has_adjacent_same_label:
                    wheel_configs[config] = arranged
                    break
                attempts += 1
            else:
                wheel_configs[config] = arranged

    return wheel_configs
    
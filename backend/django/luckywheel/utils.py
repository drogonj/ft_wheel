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

        while True:
            random.shuffle(wheel_configs[config])
            has_same_neighbors = any(
                wheel_configs[config][i]['label'] == wheel_configs[config][i + 1]['label']
                for i in range(len(wheel_configs[config]) - 1)
            )
            if not has_same_neighbors:
                break
            if len(set(item['label'] for item in wheel_configs[config])) == 1:
                break

    return wheel_configs
    
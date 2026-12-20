import json, os, random, time
from datetime import datetime, timezone
import paho.mqtt.client as mqtt

HOST = os.getenv("MQTT_HOST", "mosquitto")
USER = os.environ["MQTT_USER_SIM"]
PWD = os.environ["MQTT_PASS_SIM"]
PERIOD = int(os.getenv("PERIOD", "5"))

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

class Room:
    def __init__(self, rid, occupation, exposure):
        self.id, self.occ, self.expo = rid, occupation, exposure   # expo : °C ajoutés
        self.co2 = 450 + random.uniform(-20, 20)
        self.temp, self.hum, self.vent = 23.0, 50.0, "OFF"

    def step(self):
        on = self.vent == "ON"
        k = 0.02 + (0.12 if on else 0)                       # ventilation = extraction plus forte
        self.co2 += self.occ * 0.4 - (self.co2 - 420) * k + random.uniform(-3, 3)
        t_target = 22 + self.expo + self.occ * 0.05 - (3 if on else 0)
        self.temp += 0.03 * (t_target - self.temp) + random.uniform(-0.05, 0.05)
        h_target = 45 + self.occ * 0.3 - (5 if on else 0)
        self.hum += 0.03 * (h_target - self.hum) + random.uniform(-0.2, 0.2)

    def telemetry(self):
        return {"device_id": f"{self.id}-capteur", "room": self.id, "ts": now(),
                "temperature": round(self.temp, 1), "humidite": round(self.hum, 1),
                "co2": round(self.co2)}

rooms = {r.id: r for r in [Room("salle1", 25, 2.0), Room("salle2", 3, 0.0), Room("salle3", 12, 1.0)]}

def publish_state(c, r):
    c.publish(f"smartenv/{r.id}/actuator/state",
              json.dumps({"device_id": f"{r.id}-vent", "room": r.id, "ts": now(), "state": r.vent}),
              qos=1, retain=True)

def on_connect(c, u, flags, rc):
    print("Connecté au broker, rc =", rc, flush=True)
    if rc == 0:
        c.subscribe([("smartenv/+/actuator/cmd", 1), ("smartenv/sim/degrade", 1)])
        for r in rooms.values():
            publish_state(c, r)

def on_message(c, u, msg):
    try:
        data = json.loads(msg.payload)
        if msg.topic == "smartenv/sim/degrade":              # ex. {"room":"salle1","metric":"co2","value":1800}
            r = rooms[data["room"]]
            setattr(r, {"co2": "co2", "temperature": "temp", "humidite": "hum"}[data["metric"]], float(data["value"]))
            print("DÉGRADATION", data, flush=True)
        else:                                                # commande ventilation
            r = rooms[msg.topic.split("/")[1]]
            if data["cmd"] in ("ON", "OFF"):
                r.vent = data["cmd"]
                print(f"Commande {data['cmd']} sur {r.id} ({data.get('source')})", flush=True)
                publish_state(c, r)
    except Exception as e:
        print("Message invalide ignoré :", e, flush=True)

client = mqtt.Client(client_id="simulator")
client.username_pw_set(USER, PWD)
client.on_connect, client.on_message = on_connect, on_message
client.reconnect_delay_set(min_delay=1, max_delay=30)       # reconnexion automatique
client.connect_async(HOST, 1883, 60)
client.loop_start()

while True:
    for r in rooms.values():
        r.step()
        client.publish(f"smartenv/raw/{r.id}/telemetry", json.dumps(r.telemetry()), qos=1)
    time.sleep(PERIOD)
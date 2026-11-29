from flask import Flask
from flask_cors import CORS

from .src.contact import contact
from .src.visits import visits
from .src.geolocation import init_geolocation

app = Flask(__name__)
init_geolocation(app)
CORS(app)
app.register_blueprint(visits)
app.register_blueprint(contact)

@app.get("/api/health")
def health():
    return {"status": "ok"}

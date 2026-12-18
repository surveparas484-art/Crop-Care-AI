from ._common import APIHandler, OPENROUTER_API_KEY

class handler(APIHandler):
    def do_GET(self):
        self.send_json({"aiEnabled": bool(OPENROUTER_API_KEY), "liveDataEnabled": True})

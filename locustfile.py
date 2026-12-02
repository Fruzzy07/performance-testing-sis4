"""
locustfile.py - workload model for the SIS 4 performance test.

Run it (PowerShell), with target.py already running:
    locust -f locustfile.py --host http://127.0.0.1:8000
Then open http://localhost:8089

Workload model:
  * 70 % "browse the catalogue"  -> GET /items
  * 30 % "open one item"         -> GET /items/<id>, id random in 1..100
  * think time 0.5-1.5 s (uniform, mean 1.0 s) between actions
"""
import random
from urllib.parse import urlparse

from locust import HttpUser, between, events, task
from locust.exception import StopUser

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
CATALOGUE_SIZE = 100


def is_local(url):
    return urlparse(url or "").hostname in ALLOWED_HOSTS


@events.test_start.add_listener
def refuse_non_local_hosts(environment, **kwargs):
    """Safety guard: this test may only ever hit the local machine."""
    if not is_local(environment.host):
        print(f"REFUSED: {environment.host!r} is not local. Only 127.0.0.1 may be tested.")
        environment.process_exit_code = 2
        environment.runner.quit()


class CatalogueUser(HttpUser):
    # Think time: a real user pauses between actions. Without it one virtual
    # user would generate the load of about twenty real ones.
    wait_time = between(0.5, 1.5)

    def on_start(self):
        # second line of defence: a user never sends a request to a non-local host
        if not is_local(self.host):
            raise StopUser()

    @task(7)
    def list_items(self):
        with self.client.get("/items", name="GET /items", catch_response=True) as resp:
            if resp.status_code != 200:
                resp.failure(f"status {resp.status_code}")
                return
            try:
                data = resp.json()
            except ValueError:
                resp.failure("response is not JSON")
                return
            if not data.get("ok") or data.get("count") != CATALOGUE_SIZE:
                resp.failure(f"unexpected body: count={data.get('count')}")
            else:
                resp.success()

    @task(3)
    def view_item(self):
        item_id = random.randint(1, CATALOGUE_SIZE)
        # name= groups all ids into one row in the statistics
        with self.client.get(f"/items/{item_id}", name="GET /items/[id]",
                             catch_response=True) as resp:
            if resp.status_code != 200:
                resp.failure(f"status {resp.status_code}")
                return
            try:
                data = resp.json()
            except ValueError:
                resp.failure("response is not JSON")
                return
            if data.get("item", {}).get("id") != item_id:
                resp.failure("wrong item returned")
            else:
                resp.success()

"""
locustfile.py (SIS 4) - Mixed catalog workload (60% list, 30% detail, 10% search).

Run headless example:
    locust -f locustfile.py --host 127.0.0.1:8001 --headless -u 100 -r 20 -t 45s --csv results/u100
"""
from locust import HttpUser, between, task


class CatalogUser(HttpUser):
    wait_time = between(0.5, 1.5)  # Average think time: 1.0 s

    @task(6)
    def list_items(self):
        self.client.get("/items", name="GET /items")

    @task(3)
    def view_item(self):
        self.client.get("/items/42", name="GET /items/[id]")

    @task(1)
    def search_items(self):
        self.client.get("/search?q=widget", name="GET /search")

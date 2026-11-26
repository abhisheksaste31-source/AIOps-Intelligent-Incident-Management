import json
from ssh_client import run_command


# Load Server Inventory
with open("/opt/aiops/servers.json") as f:
    INVENTORY = json.load(f)


# Collect SSH Evidence
def collect_evidence(instance, service=None):

    if instance not in INVENTORY:
        return {"error": "Server not found"}

    host = INVENTORY[instance]["host"]
    user = INVENTORY[instance]["user"]

    # System Investigation
    commands = {

        "top":
            "top -bn1 | head -20",

        "memory":
            "free -m",

        "disk":
            "df -h",

        "uptime":
            "uptime",

        "failed_services":
            "systemctl --failed",

        "top_cpu_process":
            "ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -10",

        "top_memory_process":
            "ps -eo pid,comm,%cpu,%mem --sort=-%mem | head -10"
    }

    # Nginx Investigation
    if service == "nginx" and instance == "TEST-1":

        commands.update({

            "nginx_status":
                "systemctl status nginx --no-pager -l || true",

            "nginx_active":
                "systemctl is-active nginx || true",

            "nginx_logs":
                "sudo -n journalctl -u nginx -n 30 --no-pager",

            "nginx_config":
                "sudo -n nginx -t 2>&1",

            "nginx_http":
                "curl -I --max-time 5 http://127.0.0.1:80",

            "nginx_stub_status":
                "curl -fsS --max-time 5 http://127.0.0.1:8080/stub_status",

            "nginx_exporter_status":
                "systemctl is-active nginx-exporter || true",

            "nginx_metrics":
                "curl -fsS --max-time 5 http://127.0.0.1:9113/metrics | grep '^nginx_up '"
        })

    evidence = {}

    for name, command in commands.items():

        evidence[name] = run_command(
            host,
            user,
            command
        )

    return evidence


# Manual Testing
if __name__ == "__main__":

    instance = "TEST-1"

    print("\n================================")
    print("Server:", instance)
    print("Service: nginx")
    print("================================")

    result = collect_evidence(
        instance,
        service="nginx"
    )

    for name, output in result.items():

        print(f"\n--- {name.upper()} ---")
        print(output)

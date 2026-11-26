import os
import json
import time
import requests
import threading

from ssh_client import run_command


PROM_URL = os.getenv(
    "PROM_URL",
    "http://localhost:9090"
)

AUTO_REMEDIATE = (
    os.getenv("AUTO_REMEDIATE", "false").lower() == "true"
)

with open("/opt/aiops/servers.json") as f:
    INVENTORY = json.load(f)


ALLOWED_SERVERS = {"TEST-1", "TEST-2"}

COOLDOWN = 300

LAST_ATTEMPT = {}

LOCK = threading.Lock()


# Get Prometheus Metric
def query_metric(query):

    try:

        response = requests.get(
            f"{PROM_URL}/api/v1/query",
            params={"query": query},
            timeout=10
        )

        response.raise_for_status()

        data = response.json()["data"]["result"]

        if len(data) != 1:
            return "Unavailable"

        return data[0]["value"][1]

    except Exception:
        return "Unavailable"


# Get Service Monitoring Status
def get_target_status(instance, service="node_exporter"):

    label = json.dumps(instance)

    if service == "nginx":

        query = (
            'nginx_up{job="nginx",'
            f'instance={label}}}'
        )

    else:

        query = (
            'up{job="ec2-node-exporters",'
            f'instance={label}}}'
        )

    return query_metric(query)


# Automatic Remediation
def remediate(alert_name, instance):

    result = {
        "mode": "Automatic" if AUTO_REMEDIATE else "Dry Run",
        "action": "None",
        "status": "Skipped",
        "before": "Not checked",
        "after": "Not checked",
        "details": ""
    }

    # Server Validation
    if instance not in ALLOWED_SERVERS or instance not in INVENTORY:

        result["details"] = "Server not allowlisted"
        return result

    # Skip Test Alerts
    if alert_name.lower().startswith("test"):

        result["details"] = "Test alert - remediation skipped"
        return result

    # Select Service
    if alert_name == "InstanceDown":

        service = "node_exporter"

    elif alert_name == "NginxDown" and instance == "TEST-1":

        service = "nginx"

    else:

        result["details"] = "Investigation only for this alert"
        return result

    host = INVENTORY[instance]["host"]
    user = INVENTORY[instance]["user"]

    cooldown_key = (instance, service)

    with LOCK:

        # Check Nginx Exporter Connectivity
        if service == "nginx":

            exporter_status = query_metric(
                'up{job="nginx",'
                f'instance={json.dumps(instance)}}}'
            )

            if exporter_status != "1":

                result["details"] = (
                    "Nginx exporter unavailable. "
                    "Investigate exporter or network."
                )

                return result

        # Verify Alert Condition
        target_status = get_target_status(
            instance,
            service
        )

        result["before"] = target_status

        if target_status != "0":

            result["details"] = (
                "Down condition not confirmed"
            )

            return result

        # Check Actual Service Status
        service_status = run_command(
            host,
            user,
            f"systemctl is-active {service}.service || true"
        ).strip()

        if service_status == "active":

            result["details"] = (
                "Service already running. "
                "Investigate scrape or network failure."
            )

            return result

        if service_status not in ("inactive", "failed"):

            result["details"] = (
                "SSH or service status could not be verified"
            )

            return result

        # Validate Nginx Configuration
        if service == "nginx":

            config_status = run_command(
                host,
                user,
                "sudo -n nginx -t 2>&1"
            )

            if (
                config_status.startswith(
                    ("SSH Error:", "Command Failed:")
                )
                or "test is successful" not in config_status
            ):

                result["status"] = "Failed"

                result["details"] = (
                    "Nginx configuration validation failed. "
                    "Manual investigation required."
                )

                return result

        # Select Recovery Action
        if service == "nginx":

            action = "start"

        else:

            action = "restart"

        result["action"] = (
            f"{action.capitalize()} {service}.service"
        )

        # Dry Run Mode
        if not AUTO_REMEDIATE:

            result["status"] = "Dry Run"

            result["details"] = (
                "Recovery recommended but not executed"
            )

            return result

        # Cooldown Protection
        now = time.monotonic()

        if now - LAST_ATTEMPT.get(
            cooldown_key,
            -COOLDOWN
        ) < COOLDOWN:

            result["details"] = "Remediation cooldown active"

            return result

        LAST_ATTEMPT[cooldown_key] = now

        print(
            f"Remediation Started: {instance} - {service}",
            flush=True
        )

        # Execute Recovery
        output = run_command(
            host,
            user,
            f"sudo -n systemctl {action} {service}.service"
        )

        if output.startswith(
            ("SSH Error:", "Command Failed:")
        ):

            result["status"] = "Failed"
            result["details"] = output

            return result

        # Verify Service Recovery
        service_status = run_command(
            host,
            user,
            f"systemctl is-active {service}.service || true"
        ).strip()

        if service_status != "active":

            result["status"] = "Failed"

            result["details"] = (
                "Service recovery not verified"
            )

            return result

        # Wait for Prometheus
        result["status"] = "Verification Pending"

        result["details"] = (
            "Service active; waiting for Prometheus"
        )

        for attempt in range(6):

            time.sleep(10)

            target_status = get_target_status(
                instance,
                service
            )

            result["after"] = target_status

            if target_status == "1":

                result["status"] = "Recovered"

                result["details"] = (
                    f"{service} active and "
                    "Prometheus metric recovered"
                )

                print(
                    f"Remediation Successful: "
                    f"{instance} - {service}",
                    flush=True
                )

                return result

        return result

import paramiko

KEY = "/root/.ssh/aiops_rsa"


def run_command(host, user, command):

    ssh = paramiko.SSHClient()

    ssh.load_system_host_keys()

    ssh.set_missing_host_key_policy(
        paramiko.RejectPolicy()
    )

    try:

        ssh.connect(
            hostname=host,
            username=user,
            key_filename=KEY,
            timeout=10,
            auth_timeout=10,
            banner_timeout=10,
            allow_agent=False,
            look_for_keys=False
        )

        stdin, stdout, stderr = ssh.exec_command(
            command,
            timeout=15
        )

        output = stdout.read().decode(errors="replace")
        error = stderr.read().decode(errors="replace")

        if stdout.channel.recv_exit_status() != 0:
            return f"Command Failed: {error}"

        return output

    except Exception as e:

        return f"SSH Error: {type(e).__name__}: {e}"

    finally:

        ssh.close()


import getpass
import subprocess
import time
import sys
import os
from pathlib import Path
import argparse

HOST = "root@192.168.1.125"

SERVICE = (
    "xyz.openbmc_project.Hwmon-"
    "90dc5dd3857daeb224c11f832395c5c454995ef20ee9cda4c1747f544f1f8541"
    ".Hwmon1"
)

PATH = "/xyz/openbmc_project/sensors/voltage/vbat"
INTERFACE = "xyz.openbmc_project.Sensor.Value"


password = os.getenv("BMC_PASSWORD")

if not password:
    password = getpass.getpass("BMC Password: ")


def run_robot_tests():

    robot_dir = Path(
        os.environ["ROBOT_REPO"]
    ).expanduser().resolve()

    env = os.environ.copy()

    env["PATH"] = (
        str(robot_dir / "bin")
        + os.pathsep
        + env["PATH"]
    )


    cmd = [
        sys.executable,
        "-m", "robot",
        "-v", "OPENBMC_HOST:192.168.1.125",
        "-v", "OPENBMC_USERNAME:root",
        "-v", f"OPENBMC_PASSWORD:{password}",
        "--outputdir", "results/fault_vbat_negative",
        "templates/test_openbmc_setup.robot"
    ]

    result = subprocess.run(
        cmd,
        cwd=robot_dir,
        env=env
    )

    return result.returncode


def execute(*args):

    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=5",
        HOST,
        *args
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=15
    )

    if result.returncode != 0:
        print("=== Command Failed ===")
        print("Command:", " ".join(cmd))
        print("Return Code:", result.returncode)
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)

        result.check_returncode()

    return result.stdout.strip()


def read_sensor():
    result = execute(
        "busctl", "get-property",
        SERVICE, PATH, INTERFACE, "Value"
    )

    return float(result.split()[1])


def inject_sensor(value):
    execute(
        "busctl", "--", "set-property",
        SERVICE, PATH, INTERFACE,
        "Value", "d", str(value)
    )

parser = argparse.ArgumentParser(
    description="OpenBMC Sensor Fault Injector"
)

parser.add_argument(
    "value",
    type=float,
    help="Sensor value to inject"
)

parser.add_argument(
    "--samples",
    type=int,
    default=10,
    help="Number of samples"
)

parser.add_argument(
    "--interval",
    type=float,
    default=1.0,
    help="Sampling interval in seconds"
)

args = parser.parse_args()

fault_value = args.value


original_value = read_sensor()

print("Original:", original_value)

try:
    # 1. Inject fault
    inject_sensor(fault_value)

    actual_value = read_sensor()

    if actual_value != fault_value:
        raise RuntimeError("Fault injection failed")

    print("Injected:", actual_value)

    # 2. Verify injected value
    for i in range(args.samples):

        value = read_sensor()

        print(f"Sample {i + 1}: {value}")

        if value != fault_value:
            raise RuntimeError(
                "Injected value was overwritten"
            )

        time.sleep(args.interval)

    # 3. Run Robot Framework
    robot_rc = run_robot_tests()

    print("Robot exit code:", robot_rc)

    # 4. Verify fault after testing
    after_test = read_sensor()

    print("After Robot:", after_test)

    if after_test != fault_value:
        raise RuntimeError(
            "Fault changed during Robot execution"
        )

finally:
    # 5. Restore original value
    inject_sensor(original_value)

    restored_value = read_sensor()

    print("Restored:", restored_value)

    if restored_value != original_value:
        raise RuntimeError("Restore failed")

"""
DevOps Detective - Step 1: Data Preparation
Converts RCAEval and Loghub Apache into standard incident JSON for ChromaDB.

Usage:
    python prepare_data.py

Output:
    data/processed/incidents.json   <- ready to load into ChromaDB
"""

import os
import json
import pandas as pd
from pathlib import Path


# -- CONFIG -----------------------------------------------------------------------

RCAEVAL_PATH = r"d:\Projects\AI Root Cause Analyzer\RCAEval\data\online-boutique"
LOGHUB_PATH  = r"d:\Projects\AI Root Cause Analyzer\loghub\Apache\Apache_2k.log_structured.csv"
OUTPUT_PATH  = r"d:\Projects\AI Root Cause Analyzer\data\processed\incidents.json"

# Metrics we care about - one per service (CPU + latency + error rate)
# These columns exist in RCAEval data.csv
SYMPTOM_METRICS = {
    "adservice":            ("adservice_cpu",       "adservice_latency",    "adservice_error"),
    "cartservice":          ("cartservice_cpu",      "cartservice_latency",  "cartservice_error"),
    "checkoutservice":      ("checkoutservice_cpu",  "checkoutservice_latency", "checkoutservice_error"),
    "currencyservice":      ("currencyservice_cpu",  "currencyservice_latency", "currencyservice_error"),
    "productcatalogservice":("productcatalogservice_cpu","productcatalogservice_latency","productcatalogservice_error"),
}

# Human-readable symptom templates per fault type
FAULT_SYMPTOMS = {
    "cpu":   "{service} CPU spiking to {cpu:.0f}%, frontend latency degraded to {latency:.0f}ms, error rate rising {err_mins} minutes after fault injection",
    "mem":   "{service} memory usage climbing to {cpu:.0f}%, response times increasing, OOMKill risk after {err_mins} minutes",
    "delay": "network delay injected on {service}, latency spike to {latency:.0f}ms, downstream services timing out after {err_mins} minutes",
    "disk":  "disk I/O saturation on {service}, CPU elevated to {cpu:.0f}%, service degraded after {err_mins} minutes",
    "loss":  "packet loss injected on {service}, intermittent errors appearing, frontend error rate rising after {err_mins} minutes",
}

FAULT_ROOT_CAUSE = {
    "cpu":   "CPU saturation on {service} caused by runaway process or resource contention, cascading latency to dependent services",
    "mem":   "Memory exhaustion on {service} - likely memory leak or insufficient limits, causing OOM pressure",
    "delay": "Network delay fault on {service} causing timeout cascades across dependent microservices",
    "disk":  "Disk I/O bottleneck on {service} starving CPU and causing service degradation",
    "loss":  "Packet loss on {service} network interface causing intermittent failures and retry storms",
}

FAULT_FIX = {
    "cpu":   "identify and kill runaway process on {service} pod, or scale horizontally with kubectl scale",
    "mem":   "restart {service} pod to clear memory, then investigate leak - kubectl rollout restart deployment/{service}",
    "delay": "remove network policy or traffic shaping rule causing delay on {service}",
    "disk":  "clear disk space or expand PVC on {service}, check for log accumulation",
    "loss":  "restore network policy on {service}, check CNI plugin status",
}

FAULT_FIX_TYPE = {
    "cpu": "scale",
    "mem": "rollback",
    "delay": "investigate",
    "disk": "investigate",
    "loss": "investigate",
}

FAULT_SEVERITY = {
    "cpu": "high",
    "mem": "high",
    "delay": "medium",
    "disk": "medium",
    "loss": "medium",
}


# -- RCAEVAL PROCESSOR -------------------------------------------------------------

def extract_metrics_after_fault(df: pd.DataFrame, inject_time: int, service: str, fault: str) -> dict:
    """
    Extract peak metrics in the 5 minutes after fault injection.
    Returns a dict with cpu_peak, latency_peak, minutes_to_error.
    """
    cpu_col, lat_col, err_col = SYMPTOM_METRICS.get(service, (None, None, None))

    # Convert time column to numeric, filter post-injection window (5 min = 300s)
    df["time"] = pd.to_numeric(df["time"], errors="coerce")
    window = df[(df["time"] >= inject_time) & (df["time"] <= inject_time + 300)]

    if window.empty:
        window = df.tail(100)  # fallback: use last 100 rows

    cpu_peak     = window[cpu_col].max()     if cpu_col in window.columns else 80.0
    latency_peak = window[lat_col].max()     if lat_col in window.columns else 1500.0
    err_series   = window[err_col]           if err_col in window.columns else pd.Series([0])

    # Minutes until errors start appearing
    err_start = err_series[err_series > 0]
    if not err_start.empty:
        first_err_time = window.loc[err_start.index[0], "time"]
        err_mins = max(1, round((first_err_time - inject_time) / 60))
    else:
        err_mins = 3  # sensible default

    return {
        "cpu":      float(cpu_peak)     if pd.notna(cpu_peak)     else 80.0,
        "latency":  float(latency_peak) if pd.notna(latency_peak) else 1500.0,
        "err_mins": int(err_mins),
    }


def process_rcaeval(base_path: str) -> list[dict]:
    """
    Walk RCAEval online-boutique folder structure and produce incident records.
    Expected structure: {service}_{fault}/{case_number}/data.csv + inject_time.txt
    """
    incidents = []
    base = Path(base_path)

    if not base.exists():
        print(f"[WARN] RCAEval path not found: {base_path}")
        return incidents

    for case_dir in sorted(base.iterdir()):
        if not case_dir.is_dir():
            continue

        # Parse service and fault from folder name e.g. "adservice_cpu"
        parts = case_dir.name.rsplit("_", 1)
        if len(parts) != 2:
            continue
        service, fault = parts
        if fault not in FAULT_SYMPTOMS:
            continue

        # Walk each repetition sub-folder
        for rep_dir in sorted(case_dir.iterdir()):
            if not rep_dir.is_dir():
                continue

            data_file   = rep_dir / "data.csv"
            inject_file = rep_dir / "inject_time.txt"

            if not data_file.exists():
                print(f"[SKIP] No data.csv in {rep_dir}")
                continue

            try:
                df = pd.read_csv(data_file)
            except Exception as e:
                print(f"[SKIP] Failed to read {data_file}: {e}")
                continue

            # Read inject time (unix timestamp)
            inject_time = None
            if inject_file.exists():
                try:
                    inject_time = int(inject_file.read_text().strip())
                except Exception:
                    pass
            if inject_time is None:
                # Fallback: use midpoint of time column
                df["time"] = pd.to_numeric(df["time"], errors="coerce")
                inject_time = int(df["time"].median())

            metrics = extract_metrics_after_fault(df, inject_time, service, fault)

            # Build natural language fields from templates
            symptoms   = FAULT_SYMPTOMS[fault].format(service=service, **metrics)
            root_cause = FAULT_ROOT_CAUSE[fault].format(service=service)
            fix        = FAULT_FIX[fault].format(service=service)

            incident_id = f"rcaeval-ob-{service}-{fault}-{rep_dir.name}"

            incident = {
                "id":          incident_id,
                "source":      "rcaeval",
                "symptoms":    symptoms,
                "service":     service,
                "fault_type":  fault,
                "severity":    FAULT_SEVERITY[fault],
                "root_cause":  root_cause,
                "fix":         fix,
                "fix_type":    FAULT_FIX_TYPE[fault],
                "outcome":     "resolved",
                "tags":        [service, fault, "microservice", "online-boutique"],
            }

            incidents.append(incident)
            print(f"[OK]   {incident_id}")

    return incidents


# -- LOGHUB APACHE PROCESSOR -------------------------------------------------------

# Map Loghub event IDs to incident knowledge
APACHE_EVENT_INCIDENTS = {
    "E3": {
        "symptoms":   "Apache mod_jk child workerEnv entering error state repeatedly, JK connector failures accumulating",
        "root_cause": "mod_jk worker process crashed or became unresponsive, connector reporting error state",
        "fix":        "restart Apache service and check mod_jk configuration - service apache2 restart",
        "fix_type":   "restart",
        "severity":   "high",
        "tags":       ["apache", "mod_jk", "worker", "connector"],
    },
    "E4": {
        "symptoms":   "Apache returning 403 Forbidden - directory index access blocked by server rule, client requests rejected",
        "root_cause": "directory listing disabled via Options -Indexes in Apache config, or incorrect DocumentRoot permissions",
        "fix":        "check Apache config for Options directive and file system permissions on target directory",
        "fix_type":   "investigate",
        "severity":   "medium",
        "tags":       ["apache", "403", "permissions", "config"],
    },
    "E5": {
        "symptoms":   "Apache mod_jk init failure - child process not found in scoreboard, connector initialisation failing",
        "root_cause": "mod_jk scoreboard corruption or child process terminated unexpectedly during startup",
        "fix":        "restart Apache, clear mod_jk scoreboard file, verify worker configuration in workers.properties",
        "fix_type":   "restart",
        "severity":   "high",
        "tags":       ["apache", "mod_jk", "init", "scoreboard"],
    },
}


def process_loghub_apache(csv_path: str) -> list[dict]:
    """
    Read Apache_2k.log_structured.csv and convert error event clusters
    into incident records.
    """
    incidents = []
    path = Path(csv_path)

    if not path.exists():
        print(f"[WARN] Loghub Apache path not found: {csv_path}")
        return incidents

    try:
        df = pd.read_csv(path)
    except Exception as e:
        print(f"[SKIP] Failed to read Apache CSV: {e}")
        return incidents

    # Only work with error-level events
    error_df = df[df["Level"] == "error"].copy()

    for event_id, template in APACHE_EVENT_INCIDENTS.items():
        subset = error_df[error_df["EventId"] == event_id]
        if subset.empty:
            continue

        count = len(subset)
        incident_id = f"loghub-apache-{event_id.lower()}"

        incident = {
            "id":         incident_id,
            "source":     "loghub-apache",
            "symptoms":   f"{template['symptoms']} ({count} occurrences in log)",
            "service":    "apache",
            "fault_type": "service-error",
            "severity":   template["severity"],
            "root_cause": template["root_cause"],
            "fix":        template["fix"],
            "fix_type":   template["fix_type"],
            "outcome":    "resolved",
            "tags":       template["tags"],
        }

        incidents.append(incident)
        print(f"[OK]   {incident_id} ({count} log occurrences)")

    return incidents


# -- MAIN -------------------------------------------------------------------------

def main():
    print("\n-- Processing RCAEval --------------------------------------------------")
    rcaeval_incidents = process_rcaeval(RCAEVAL_PATH)

    print("\n-- Processing Loghub Apache --------------------------------------------")
    apache_incidents = process_loghub_apache(LOGHUB_PATH)

    all_incidents = rcaeval_incidents + apache_incidents

    # Sanity check - flag any record missing critical fields
    required = {"id", "symptoms", "root_cause", "fix"}
    bad = [i["id"] for i in all_incidents if not required.issubset(i.keys())]
    if bad:
        print(f"\n[WARN] {len(bad)} records missing required fields: {bad}")

    # Write output
    out_path = Path(OUTPUT_PATH)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(all_incidents, f, indent=2)

    print(f"\n-- Done --------------------------------------------------------")
    print(f"Total incidents : {len(all_incidents)}")
    print(f"  RCAEval       : {len(rcaeval_incidents)}")
    print(f"  Loghub Apache : {len(apache_incidents)}")
    print(f"Output          : {OUTPUT_PATH}")
    print(f"\nSample record:")
    if all_incidents:
        print(json.dumps(all_incidents[0], indent=2))


if __name__ == "__main__":
    main()
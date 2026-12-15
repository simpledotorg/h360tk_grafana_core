# HEARTS360 Toolkit Core: Architecture

This document describes the architecture of `h360tk_grafana_core`: its components, how data flows through them and where each part lives in the code. It is intended for developers joining the project.

For installation, configuration and release details, see [README.md](README.md).

## Contents

1. [Overview](#1-overview)
2. [Components](#2-components)
3. [Leaf Node Data Flow](#3-leaf-node-data-flow)
4. [Leaf Node to Central Node Data Flow](#4-leaf-node-to-central-node-data-flow)
5. [Database Design](#5-database-design)
6. [Design Principles](#6-design-principles)
7. [Repository Structure](#7-repository-structure)
8. [Local Development](#8-local-development)

---

## 1. Overview

`h360tk_grafana_core` contains the source code for every HEARTS360 Toolkit Docker image: dashboards, database, file processing, exporter and importer.

This repository is **not deployed directly**. Continuous integration (CI) builds the images and publishes them to Docker Hub. Deployment repositories, such as `h360tk_demo`, pull these images and add their own configuration and branding.

The same images operate in one of two roles:

| Role | Purpose | Data held |
| --- | --- | --- |
| **Leaf Node** | Serves a single health programme or EHR | Patient-level data |
| **Central Node** | Provides a national or state-level view across many Leaf Nodes | Aggregated indicators only |

---

## 2. Components

| Component | Responsibility | Role |
| --- | --- | --- |
| **FileBrowser** | Web interface for uploading CSV and Excel files | Leaf |
| **File Processor** | Detects new uploads and loads them into the database | Leaf |
| **PostgreSQL** | Stores all data; refreshes reporting tables hourly | Leaf, Central |
| **Grafana** | Renders dashboards; manages authentication and access control | Leaf, Central |
| **Exporter** | Sends aggregated indicators to the Central Node on a schedule | Leaf |
| **Importer** | Receives and loads aggregated indicators from Leaf Nodes | Central |
| **pgAdmin** | Optional database administration interface | Leaf, Central |

### 2.1 System Context

```mermaid
flowchart TD
    User([User])

    subgraph Leaf[Leaf Node]
        FB[FileBrowser]
        FP[File Processor]
        LDB[(PostgreSQL)]
        LG[Grafana]
        EXP[Exporter]
    end

    subgraph Central[Central Node]
        SFTP[(SFTP Server)]
        IMP[Importer]
        CDB[(PostgreSQL)]
        CG[Grafana]
    end

    User --> FB --> FP --> LDB
    LDB --> LG --> User
    LDB --> EXP --> SFTP --> IMP --> CDB --> CG
```

---

## 3. Leaf Node Data Flow

### 3.1 Summary

```mermaid
flowchart LR
    A[File Upload] --> B[FileBrowser]
    B --> C[File Processor]
    C --> D[(Raw Data)]
    D --> E[Scheduled Refresh]
    E --> F[(Reporting Tables)]
    F --> G[Grafana Dashboards]
```

| Stage | Description |
| --- | --- |
| **Upload** | A user uploads a patient file through FileBrowser. |
| **Ingestion** | The File Processor parses the file and writes patients, visits, blood pressure and blood sugar readings to the raw data tables. |
| **Refresh** | Each hour, PostgreSQL recalculates the indicators into reporting tables. Administrators can also trigger a refresh from the Data Refresh dashboard. |
| **Visualisation** | Grafana queries the reporting tables. Each user sees only the organisation units their team is authorised to view. |

### 3.2 Sequence

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant FB as FileBrowser
    participant FP as File Processor
    participant DB as PostgreSQL
    participant GF as Grafana

    User->>FB: Upload CSV or Excel file
    FB->>FP: File written to upload directory
    FP->>FP: Wait for upload to complete
    FP->>DB: Insert or update raw records

    Note over DB: Hourly, or on administrator request
    DB->>DB: Rebuild reporting tables

    User->>GF: Open dashboard
    GF->>DB: Query reporting tables
    DB-->>GF: Results for authorised organisation units
    GF-->>User: Render dashboard
```

### 3.3 File Processing

```mermaid
flowchart TD
    A[File uploaded] --> B[Stored in upload directory]
    B --> C[File Processor detects change]
    C --> D{Previously processed?}
    D -- Yes --> E[Ignore]
    D -- No --> F[Validate each row]
    F -- Valid --> G[Write to database]
    F -- Invalid --> H[Skip and log]
```

All writes are upserts, so re-uploading a file updates existing records without creating duplicates.

---

## 4. Leaf Node to Central Node Data Flow

### 4.1 Summary

```mermaid
flowchart LR
    L1[Leaf Node A<br/>Exporter] -- ZIP --> S[(Central Node<br/>SFTP Server)]
    L2[Leaf Node B<br/>Exporter] -- ZIP --> S
    S --> I[Importer] --> D[Central Node<br/>Dashboards]
```

| Stage | Description |
| --- | --- |
| **Export** | The Exporter on each Leaf Node packages its aggregated indicators and organisation units into a ZIP file and uploads it to the Central Node over SFTP. |
| **Import** | The Importer on the Central Node retrieves new ZIP files, validates them and loads their contents. |
| **Mapping** | [config/orgunit_mapping/mapping.yaml](config/orgunit_mapping/mapping.yaml) defines where each Leaf Node's organisation units sit in the national hierarchy. |

### 4.2 Sequence

```mermaid
sequenceDiagram
    autonumber
    participant EXP as Exporter (Leaf)
    participant LDB as Leaf Database
    participant SFTP as SFTP Server (Central)
    participant IMP as Importer (Central)
    participant CDB as Central Database
    participant GF as Grafana (Central)

    Note over EXP: Scheduled run
    EXP->>LDB: Read reporting tables and organisation units
    EXP->>SFTP: Upload SOURCE_KEY.zip

    Note over IMP: Scheduled run
    IMP->>SFTP: Download new ZIP files
    IMP->>IMP: Validate and map organisation units
    IMP->>CDB: Replace data for this source

    GF->>CDB: Query reporting tables
```

---

## 5. Database Design

The system uses a single database, `heart360tk_database`, divided into three schemas:

| Schema | Contents |
| --- | --- |
| `heart360tk_schema` | Raw data: organisation units, patients, encounters, blood pressure and blood sugar readings |
| `heart360tk_reporting` | Reporting tables read by dashboards; refresh, export and import logs |
| `grafana_schema` | Grafana users, teams and configuration |

Organisation units (for example region, district and facility) are stored as a hierarchy in the `org_units` table.

---

## 6. Design Principles

- **Privacy by design:** patient-level data never leaves the Leaf Node; only aggregated indicators are shared.
- **Precomputed reporting:** dashboards read reporting tables rather than raw data, keeping them fast as data grows.
- **Idempotent ingestion:** re-processing a file or ZIP produces the same result without duplicates.
- **One codebase, two roles:** Leaf and Central Nodes run the same images, configured by environment settings.

---

## 7. Repository Structure

| Directory | Contents |
| --- | --- |
| `docker_build/` | Dockerfiles for each image |
| `grafana_provisioning/` | Dashboards, data sources and Grafana configuration |
| `pg_init_scripts/` | Database initialisation scripts; `migrations/` holds upgrade scripts |
| `inotify_scripts/` | File Processor and reference ingestion script |
| `exporter_scripts/` | Exporter |
| `importer_scripts/` | Importer |
| `config/orgunit_mapping/` | Organisation unit mapping for Central Nodes |
| `.github/workflows/` | CI pipelines for building, testing and publishing images |

---

## 8. Local Development

Build and start all services from local source:

```bash
docker compose up -d --build
```

| Service | URL |
| --- | --- |
| Grafana | http://localhost:3000 |
| FileBrowser | http://localhost:8080 |
| pgAdmin | http://localhost:5050 |

Credentials and configuration options are documented in [README.md](README.md).

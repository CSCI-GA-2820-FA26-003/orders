# NYU DevOps Orders Service

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python](https://img.shields.io/badge/Language-Python-blue.svg)](https://python.org/)
[![Build Status](https://github.com/CSCI-GA-2820-FA26-003/orders/actions/workflows/ci.yml/badge.svg)](https://github.com/CSCI-GA-2820-FA26-003/orders/actions)
[![codecov](https://codecov.io/gh/CSCI-GA-2820-FA26-003/orders/graph/badge.svg?branch=master)](https://codecov.io/gh/CSCI-GA-2820-FA26-003/orders)

A RESTful microservice for managing customer **Orders** and the **Items** that belong to them.
Created for NYU DevOps and Agile Methodologies 003/4 Fall 2026.

## Overview

The Orders service lets clients create, read, update, list, and delete Orders, and
add, read, update, list, and delete the Items within an Order. Each Order belongs to a customer
and holds a collection of Items; each Item is a single line of an Order (a product,
a quantity, and a unit price). The service is built with Flask and SQLAlchemy and
stores its data in PostgreSQL.

The `/service` folder contains the `models` package with the `Order` and `Item`
models, `routes.py` with the REST API, and `static` with the admin page. The `/tests`
folder contains test suites for the models and the routes, and the `/features` folder
contains the browser tests for the admin page.

## Prerequisites

The development environment runs entirely inside a Docker container, so you only
need the following installed on your computer:

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine on Linux)
- [Visual Studio Code](https://code.visualstudio.com/)
- The [Dev Containers](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
  extension for VSCode

## Initial Setup

1. Clone the repository and open it in VSCode:

   ```bash
   git clone https://github.com/CSCI-GA-2820-FA26-003/orders.git
   cd orders
   code .
   ```

2. Make sure Docker is running.
3. When VSCode prompts you, click **Reopen in Container**. Otherwise open the Command
   Palette (`Ctrl+Shift+P` / `Cmd+Shift+P`) and run
   **Dev Containers: Reopen in Container**.

The first build takes a few minutes. VSCode uses `.devcontainer/docker-compose.yml`
to start two containers: `app`, where you develop and run the service, and
`postgres`, a PostgreSQL 15 database. All of the commands below are run in the
VSCode terminal inside the `app` container.

## Dependencies

You do not need to install dependencies yourself. When the dev container image is
built, the `.devcontainer/Dockerfile` runs `pipenv install --system --dev`, which
installs every package in `Pipfile.lock` (Flask, SQLAlchemy, psycopg, pytest,
coverage, flake8, pylint, and so on).

If you change the `Pipfile`, or a package is missing, install the dependencies
manually from inside the container:

```bash
make install    # runs: sudo pipenv install --system --dev
```

To pick up dependency changes for everyone, rebuild the container with
**Dev Containers: Rebuild Container**.

## Database Configuration

The service reads its database connection from the `DATABASE_URI` environment
variable. The dev container sets it in `.devcontainer/docker-compose.yml`:

```text
DATABASE_URI=postgresql+psycopg://postgres:pgs3cr3t@postgres:5432/postgres
```

| Setting  | Value                                                |
| -------- | ---------------------------------------------------- |
| Driver   | `postgresql+psycopg` (SQLAlchemy with psycopg 3)     |
| Host     | `postgres` (the database container's hostname)       |
| Port     | `5432`                                               |
| User     | `postgres`                                           |
| Password | `pgs3cr3t`                                           |
| Database | `postgres`                                           |

If `DATABASE_URI` is not set, `service/config.py` falls back to
`postgresql+psycopg://postgres:postgres@localhost:5432/postgres`. The database data
is kept in the `postgres` Docker volume, so it survives container restarts. To reach
the database from your own computer, uncomment the `ports` section of the `postgres`
service in `docker-compose.yml` and rebuild the container.

**Database initialization:** you do not need to create the tables by hand. When the
service starts, it calls `db.create_all()`, which creates any tables that do not
exist yet and leaves existing tables and data alone.

## Starting the Service

1. Open a terminal in VSCode (inside the dev container).
2. Start the service with either command:

   ```bash
   make run        # runs honcho start
   # or
   honcho start
   ```

   Honcho runs the `web` process in the `Procfile`, which starts gunicorn on
   `0.0.0.0:$PORT`. `PORT` is set to `8080` in the dev container.
3. The service is available at **<http://localhost:8080>**. Port 8080 is forwarded
   from the container, so you can open it in your browser or call it from your
   computer. Check that it is up with:

   ```bash
   curl -i http://localhost:8080/
   ```

4. Press `Ctrl+C` to stop the service.

All request and response bodies are JSON.

## Deploying to Local K3s

Run these commands from the repository root **inside the dev container**, with
Docker running. The dev container installs `docker`, `k3d`, `kubectl`, `make`,
`curl`, and `jq`. Stop `make run` first so port **8080** is available; port
**5000** must also be available for the local image registry.

```bash
make cluster
make build
make push
make deploy
```

- `make cluster` creates the `nyu-devops` K3s cluster using K3d, with one server,
  one worker, the `cluster-registry` container, and Traefik ingress. It maps the
  load balancer's port 80 to the dev container's port 8080.
- `make build` builds `localhost:5000/orders:1.0`; `make push` uploads it to the
  registry. Docker uses the registry's published port at `localhost:5000`, while
  K3s uses the mirror in [config/registries.yaml](config/registries.yaml) to pull
  the same image from `http://cluster-registry:5000` on the Docker network.
- `make deploy` first applies [k8s/postgres/](k8s/postgres/) and waits for
  PostgreSQL, then renders the selected image into a temporary deployment manifest
  and applies it with the Orders Service and Ingress from [k8s/](k8s/).
  It waits for Orders to be ready, then for Traefik to be created and ready.
  It uses context `k3d-nyu-devops` and namespace `default` explicitly.
  Each wait has a 180-second timeout; slower machines can use
  `make deploy DEPLOY_TIMEOUT=300s`.

Check that both application pods are Running and Ready:

```bash
kubectl --context k3d-nyu-devops get pods
curl -i http://localhost:8080/health
```

The health request goes through ingress and returns **200 OK** with
`{"status":"OK"}`. VSCode forwards port 8080 to your computer as well.

Create an order through the same ingress:

```bash
curl -i http://localhost:8080/api/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":42,"items":[{"product_id":789,"quantity":2,"unit_price":12.50}]}'
```

Expect **201 Created**. Read it back using the returned `id` with
`GET /api/orders/<id>`. The Kubernetes service stores orders in the `orders` database
in the PostgreSQL StatefulSet; this is separate from the dev container's Compose
database. The StatefulSet's persistent volume preserves data across pod restarts.
The credentials in [k8s/postgres/secret.yaml](k8s/postgres/secret.yaml) are for
local development only.

For an automated check of health, order creation, and the saved Order and Item
rows directly in PostgreSQL, run:

```bash
make smoke-test
```

The check creates and deletes its own test order. After lint and the test coverage
gate pass, CI runs the four deployment commands and this check against a fresh
cluster.

After changing the service, choose a new image tag and use it consistently for
build, push, and deployment:

```bash
make build push deploy IMAGE_TAG=1.1
```

The selected image is applied directly, so changing its tag triggers one rollout.
Deploying again with the same tag does not restart Orders. Pods keep serving for
five seconds during termination so Traefik can remove their endpoints before
Gunicorn exits.
Use the same `CLUSTER` override on every target if choosing a different cluster
name; the local registry and published ports remain fixed.

To inspect a failed deployment, use `kubectl --context k3d-nyu-devops describe pod
<pod-name>`, `kubectl --context k3d-nyu-devops logs deployment/orders`, and
`kubectl --context k3d-nyu-devops logs postgres-0`.

To remove the local cluster, run `make cluster-rm`. This also removes its database
storage; create a fresh cluster with `make cluster` before deploying again.

## CD Pipeline on OpenShift

The Tekton pipeline is defined in `.tekton/`. Each teammate adds one task to
`.tekton/pipeline.yaml` in its own story, so the pipeline grows from clone to
lint, tests, build, deploy and BDD tests.

| File | Purpose |
|------|---------|
| `.tekton/pipeline.yaml` | The `cd-pipeline` definition |
| `.tekton/pipelinerun.yaml` | An example run that gets its own workspace volume |
| `.tekton/workspace.yaml` | The `pipeline-pvc` claim from the course template, not used by any run |
| `.tekton/tasks.yaml` | Custom lint, unit test, deploy, and BDD tasks |
| `.tekton/events/` | GitHub push trigger, EventListener, route, and RBAC for #109 |

The `clone` task uses the `git-clone` task that OpenShift Pipelines provides in
the `openshift-pipelines` namespace, through the cluster resolver.

### Prepare the OpenShift project

One teammate owns the team's OpenShift cluster. The GitHub webhook and the
public Orders route both point to it. To set up the same thing on your own
cluster, such as a Red Hat Developer Sandbox, do these steps once per project.

Log in with the token from the console's **Copy login command** menu, then
select the project that the pipeline deploys to:

```bash
oc login --token=<token> --server=<api-url>
oc project <project>
```

Deploy PostgreSQL from [k8s/postgres/](k8s/postgres/). This creates the
`postgres-creds` Secret, the headless `postgres` Service, and a one-replica
StatefulSet with a 1Gi volume. The Orders Deployment reads its `DATABASE_URI`
from the Secret and waits for this Service before it starts:

```bash
oc apply -f k8s/postgres/
oc rollout status statefulset/postgres --timeout=5m
oc exec postgres-0 -- pg_isready -U postgres -d orders
```

`pg_isready` reports `accepting connections` when the database is up. OpenShift
runs the container with a random user ID. This works because `PGDATA` points to
a subdirectory of the volume, which the project's `fsGroup` makes writable.

Create the `pipeline-pvc` workspace claim from the course template:

```bash
oc apply -f .tekton/workspace.yaml
oc get pvc pipeline-pvc
```

No pipeline run uses this claim. The example `.tekton/pipelinerun.yaml` and the
webhook trigger in #109 both get a new volume for each run from
`volumeClaimTemplate`, as described under [Run the pipeline](#run-the-pipeline).
On clusters whose storage class uses `WaitForFirstConsumer` (the Developer
Sandbox does), an unused claim stays `Pending`. That is expected.

The Orders route is defined in
[k8s/openshift/route.yaml](k8s/openshift/route.yaml). It is an edge TLS route
to the `orders` Service, and plain HTTP redirects to HTTPS. The pipeline's
`deploy` task applies it together with the Deployment and Service. To create
the route before the first pipeline run, apply it with the Service yourself.
Until an Orders pod is running, the route returns `503`:

```bash
oc apply -f k8s/service.yaml -f k8s/openshift/route.yaml
```

After a pipeline run has deployed Orders, check it from outside the cluster:

```bash
ORDERS_URL="https://$(oc get route orders -o jsonpath='{.spec.host}')"
curl -i "$ORDERS_URL/health"    # 200 OK with {"status":"OK"}
echo "$ORDERS_URL"              # open this in a browser for the admin page
```

The PostgreSQL credentials are the development ones from the dev container. Do
not use this project for real data.

### Run the pipeline

Apply the pipeline to your own OpenShift project and start it on `master`:

```bash
oc get serviceaccount pipeline || oc create serviceaccount pipeline
oc policy add-role-to-user edit -z pipeline
oc apply -f .tekton/tasks.yaml
oc apply -f .tekton/pipeline.yaml
PROJECT=$(oc project -q)
FS_GROUP=$(oc get namespace "$PROJECT" \
    -o jsonpath='{.metadata.annotations.openshift\.io/sa\.scc\.supplemental-groups}' | cut -d/ -f1)
RUN=$(sed -e "s/FS_GROUP/$FS_GROUP/" -e "s/ORDERS_PROJECT/$PROJECT/" \
    .tekton/pipelinerun.yaml | oc create -f - -o name)
tkn pipelinerun logs -f "${RUN##*/}"
```

Two Developer Sandbox details make the first run work:

* Pipeline runs use the `pipeline` service account. It needs permission to push
  images to the project's internal registry and apply and watch the Orders
  Deployment, Service, and Route. The commands above grant the project
  `edit` role. The cluster must also permit its managed Buildah task to run.
* `git-clone` runs as a non-root user and cannot write to a new, root-owned
  volume. Setting `fsGroup` to the first group in the project's allowed range
  makes the workspace writable. A fixed value such as `65532` is rejected by the
  project's security constraints, so read the value from the namespace as above.
  The webhook-triggered PipelineRun uses the same `fsGroup`.

Each run creates its own volume from `volumeClaimTemplate`, so overlapping runs
do not share a checkout, while the tasks inside one run still do. The webhook
trigger binds `pipeline-workspace` with the same `volumeClaimTemplate`, not
`pipeline-pvc`. The `clone` task sets `DELETE_EXISTING`, so two pushes close
together on one shared claim would delete each other's checkout. A run's volume
is deleted together with the run; see the cleanup step below before enabling
the webhook.

To build another branch, tag or commit, change `GIT_REF` in
`.tekton/pipelinerun.yaml` before creating the run.

The `clone` task reports the commit it checked out in its `COMMIT` result.
After cloning, `lint` installs the locked development dependencies in its own
temporary virtual environment and runs the same flake8 and pylint commands as
CI. Unit tests run in parallel with lint against a disposable PostgreSQL sidecar.
If both pass, the OpenShift Pipelines `buildah` task pushes the image to the
`IMAGE` repository with the PipelineRun name as its tag. The image carries an
`org.opencontainers.image.revision` label with the cloned commit, so
`skopeo inspect` or `oc image info` shows which commit it was built from.

Deploy applies the Orders Deployment and Service from `k8s/` and the TLS Route
from `k8s/openshift/`. It uses the pushed image's digest, waits up to five minutes
for rollout, and checks that the HTTPS route serves the Orders admin page.
The target project needs a running `postgres` Service and a `postgres-creds`
Secret with a `database_uri` key before the run. After a successful rollout,
`oc get route orders` shows the route host.

After deployment, `behave` runs the browser scenarios in `features/` against
the HTTPS Route returned by the deploy task. No Route URL needs to be entered
in the PipelineRun; a failed scenario fails the pipeline. The webhook trigger
passes `GIT_REPO`, `GIT_REF`, and `IMAGE` to the PipelineRun; deploy
passes its verified Route URL directly to the BDD task.

Runs targeting this project share one Route. After build, `acquire-deploy-lock`
waits for a project-scoped ConfigMap lock; the lock remains held through deploy
and BDD, and a `finally` task releases it even when either task fails. Builds
can still run concurrently. Do not deploy to the same Route outside this
pipeline while a run holds the lock. If a run is forcibly deleted or cancelled
without running its final task, inspect `oc get configmap
orders-deploy-bdd-lock -o yaml` and the holder's PipelineRun before manually
deleting a stale lock. Verify the deploy-and-BDD sequence with two overlapping
PipelineRuns on the team OpenShift cluster before relying on this queue.

### GitHub webhook trigger (#109)

The resources in `.tekton/events/` follow the `lab-openshift` EventListener,
Trigger, TriggerBinding, TriggerTemplate pattern. The GitHub interceptor checks
the webhook signature and accepts only `push` events. A CEL filter further
restricts them to this repository's non-deleted `master` branch. The binding
captures the clone URL, branch ref, and post-push commit SHA. The template uses
that SHA as `GIT_REF`, so a later push cannot change which commit this run
builds; the branch ref remains on the PipelineRun as a `git-ref` annotation.

Apply the pipeline and tasks above first. The EventListener uses the project's
`pipeline` service account. Its Triggers permissions come from the `edit` role
granted under [Run the pipeline](#run-the-pipeline), plus the cluster-wide
`get`, `list`, and `watch` on `clusterinterceptors` and `clustertriggerbindings`
that Developer Sandbox already gives it. `.tekton/events/rbac.yaml` adds only a
Role that grants `get` on the `github-webhook-secret` Secret in that project.

The manifests do not bind the cluster's `tekton-triggers-eventlistener-roles`
ClusterRole. That role still includes `create` on the removed `pipelineresources`
type, which Sandbox users do not hold, so OpenShift rejects the binding as
`Forbidden`.

Before exposing the Route, check that the service account can read every
Triggers resource the listener watches and can create PipelineRuns. Every line
must say `yes`:

```bash
SA=system:serviceaccount:$(oc project -q):pipeline
RES="eventlisteners triggers triggerbindings triggertemplates"
RES="$RES interceptors clusterinterceptors clustertriggerbindings"
for r in $RES; do
  for v in get list watch; do
    ans=$(oc auth can-i $v $r.triggers.tekton.dev --as=$SA)
    printf '%-6s %-24s %s\n' "$v" "$r" "$ans"
  done
done
oc auth can-i create pipelineruns.tekton.dev --as=$SA
```

The project must also have the PostgreSQL Service and Secret required by the
deploy task.

```bash
(
    set -euo pipefail
    PROJECT=ethan-h-xu-dev  # Change this if deploying to another project.
    oc -n "$PROJECT" get serviceaccount pipeline
    FS_GROUP=$(oc get namespace "$PROJECT" \
        -o jsonpath='{.metadata.annotations.openshift\.io/sa\.scc\.supplemental-groups}' | cut -d/ -f1)
    : "${FS_GROUP:?No supplemental group found for the OpenShift project}"
    oc -n "$PROJECT" apply -f .tekton/events/rbac.yaml

    # Enter a random shared secret; configure the identical value in GitHub.
    read -r -s -p 'Webhook secret: ' WEBHOOK_SECRET
    echo
    : "${WEBHOOK_SECRET:?Webhook secret must not be empty}"
    printf '%s' "$WEBHOOK_SECRET" | oc -n "$PROJECT" create secret generic github-webhook-secret \
        --from-file=secretToken=/dev/stdin --dry-run=client -o yaml | oc -n "$PROJECT" apply -f -
    unset WEBHOOK_SECRET

    oc -n "$PROJECT" apply -f .tekton/events/trigger_binding.yaml
    sed -e "s/FS_GROUP/$FS_GROUP/g" -e "s/ORDERS_PROJECT/$PROJECT/g" \
        .tekton/events/trigger_template.yaml | oc -n "$PROJECT" apply -f -
    oc -n "$PROJECT" apply -f .tekton/events/trigger.yaml
    oc -n "$PROJECT" apply -f .tekton/events/event_listener.yaml
    oc -n "$PROJECT" rollout status deployment/el-orders-listener --timeout=120s
    oc -n "$PROJECT" wait --for=condition=Ready eventlistener/orders-listener --timeout=120s
    oc -n "$PROJECT" apply -f .tekton/events/route.yaml
    oc -n "$PROJECT" get route orders-listener -o jsonpath='https://{.spec.host}/'
    echo
)
```

If the listener does not become ready, inspect its logs for `Forbidden` errors
with `oc -n <project> logs deployment/el-orders-listener --all-containers=true`.

Before enabling the webhook, check PVC usage and project quota with
`oc -n <project> get pvc,resourcequota`. Each run requests a 500 MiB PVC.
Prune finished Orders runs with
`tkn pipelinerun delete -n <project> --pipeline cd-pipeline --keep 2 --ignore-running`
and confirm there is room for the next run. Repeat after webhook runs finish
unless automatic pruning is configured for the project.

The repository Admin should open **Settings → Webhooks → Add webhook** for
`CSCI-GA-2820-FA26-003/orders`, set the displayed HTTPS route as Payload URL,
choose `application/json`, enter the same webhook secret, select **Just the push
event**, and keep it active. GitHub sends pushes from every branch; the listener
rejects all but `master`. The cluster owner and repository Admin can be
different people. If no teammate has repository Admin access, request it from
the instructor before this step.

To prove the acceptance criteria, merge a real PR into `master` **after** the
webhook is active. Check the webhook's GitHub Recent Deliveries for a successful
response, then inspect the newest run with
`oc get pipelineruns --sort-by=.metadata.creationTimestamp`. Its `GIT_REF`
parameter must equal the merge commit SHA. The logs from
`tkn pipelinerun logs -f <run-name>` should show clone, lint and tests, build,
lock acquisition, deploy, then behave, with lock release in the final task.
The first GitHub `ping` delivery must not create a run. The filter also rejects
pushes to other branches and pushes that delete `master`.

Test two overlapping runs on the team cluster before enabling unattended
deployments. The deploy lock prevents simultaneous deploys, but does not
guarantee commit order, and a waiter gives up after about 30 minutes. Until
superseded commits are skipped, let one run finish before merging the next PR.

To add your task, apply the current files, build your task in the OpenShift
Pipeline UI or in YAML, then export the pipeline YAML without runtime metadata
(`uid`, `resourceVersion`, `creationTimestamp`, `managedFields` and `status`).

## Running the Tests

> **Warning:** the tests delete every Order and Item in the database they connect
> to before each test case. They use the `DATABASE_URI` environment variable, which
> in the dev container points at the development database. Running `make test`
> without changing it **will erase your development data**.

### Configure a separate test database

1. Create a `testdb` database on the `postgres` server (only needed once, since it
   is kept in the Docker volume):

   ```bash
   python -c "import psycopg; psycopg.connect('postgresql://postgres:pgs3cr3t@postgres:5432/postgres', autocommit=True).execute('CREATE DATABASE testdb')"
   ```

2. Point `DATABASE_URI` at the test database for your test runs:

   ```bash
   export DATABASE_URI=postgresql+psycopg://postgres:pgs3cr3t@postgres:5432/testdb
   ```

   This only lasts for the current terminal. Use a separate terminal for
   `make run` if you want the service to keep using the development database.

3. Run the tests and the linter:

   ```bash
   make test       # pytest with coverage (>= 95%)
   make lint       # flake8 and pylint
   ```

   You can also set the variable for a single run:
   `DATABASE_URI=postgresql+psycopg://postgres:pgs3cr3t@postgres:5432/testdb make test`.

The tables are created automatically when the tests load the app, so the empty
`testdb` database is all you need.

### Resetting the database

`flask db-create` **drops all tables and recreates them**, which deletes all of
their data. It acts on the database in `DATABASE_URI`. You do **not** need to run it
before every test run, since the tests clean up their own data. Use it only when
the tables are out of date, for example after a model change adds or renames a
column (`db.create_all()` never changes tables that already exist):

```bash
flask db-create
```

### Coverage reports

`make test` measures coverage of the `service` package and fails if total coverage
is below **95%** (`--cov-fail-under=95`). A summary with missing line numbers is
printed in the terminal.

To see exactly which lines are not covered, generate an HTML report after running
the tests:

```bash
coverage html
```

The report is written to `htmlcov/` (ignored by git). The project folder is shared
between the container and your computer, so open `htmlcov/index.html` from your
local clone in a browser (or right-click it in the VSCode Explorer and choose
**Reveal in File Explorer** / **Reveal in Finder**). Click a file to see its
uncovered lines highlighted.

## Running the BDD Tests

The BDD tests open the admin page in a headless Chrome browser using Selenium. Run them
in the dev container, because its image includes Chrome and the driver. Rebuild the dev
container once so that it picks up the image and the new packages.

Start the service against the separate test database described above in one
terminal. Port 8081 avoids conflicting with the local K3s service on port 8080:

```bash
DATABASE_URI=postgresql+psycopg://postgres:pgs3cr3t@postgres:5432/testdb PORT=8081 make run
```

Run the tests in a second terminal:

```bash
BASE_URL=http://localhost:8081 behave
```

The tests read the service URL from `BASE_URL`, which defaults to
`http://localhost:8080`, and wait up to `WAIT_SECONDS` for each page element. Put
scenarios in `features/*.feature` and step definitions in `features/steps/`.
User actions and result checks use the web page. Cancellation scenarios use the
REST API only to prepare shipped and delivered fixtures. The recovery scenario
simulates one failed cancellation response, then restores real requests for the
retry. Status-filter scenarios use the REST API only to prepare orders with known
statuses and clean up their own orders afterward. Empty-result and service-error
scenarios simulate a single list response in the browser, then restore real
requests. Run the tests against a test database.

The **Find orders** panel loads all orders when the admin page opens. Enter a
positive integer **Customer ID**, select an **Order status**, or use both, then
click **Filter**. **Pending (NEW)** uses the API's `NEW` status. **Clear filter**
resets both controls and reloads all orders. The panel shows validation errors,
request failures, and **No orders found.** when the search returns no matches.

The CI build runs these Selenium scenarios against its PostgreSQL test database
after the unit tests, using Chromium and its matching driver.

## Data Model

### Order

| Field         | Type              | Notes                                                        |
| ------------- | ----------------- | ------------------------------------------------------------ |
| `id`          | integer           | Read-only, assigned by the service                           |
| `customer_id` | integer           | **Required**                                                 |
| `status`      | string            | One of `NEW`, `SHIPPED`, `DELIVERED`, `CANCELLED`; defaults to `NEW` |
| `subtotal`    | number            | Read-only, computed as the sum of the Items' `line_total`    |
| `created_at`  | ISO 8601 datetime | Read-only                                                    |
| `updated_at`  | ISO 8601 datetime | Read-only                                                    |
| `items`       | array of Item     | Optional on create                                           |

### Item

| Field        | Type    | Notes                                                       |
| ------------ | ------- | ----------------------------------------------------------- |
| `id`         | integer | Read-only, assigned by the service                          |
| `order_id`   | integer | Read-only, the Order this Item belongs to                   |
| `product_id` | integer | **Required**; must be positive for `POST /api/orders/{order_id}/items` |
| `quantity`   | integer | **Required**, between 1 and 999                             |
| `unit_price` | number  | **Required**, between 0 and 99999999.99, at most 2 decimals |
| `line_total` | number  | Read-only, computed as `quantity × unit_price`              |

## API Reference

Orders and Item API routes start with `/api/orders`. Update clients to use
these URLs; the former `/orders` URLs return JSON 404. The admin page stays
at `/`, and the database-independent health endpoint stays at `/health`.

### Routes summary

| Method   | URI                                     | Description                     | Success          |
| -------- | --------------------------------------- | ------------------------------- | ---------------- |
| `GET`    | `/`                                     | Orders admin page               | `200 OK`         |
| `POST`   | `/api/orders`                               | Create an Order                 | `201 Created`    |
| `GET`    | `/api/orders`                               | List all Orders                 | `200 OK`         |
| `GET`    | `/api/orders/{order_id}`                    | Read an Order by id             | `200 OK`         |
| `PUT`    | `/api/orders/{order_id}`                    | Update an Order                 | `200 OK`         |
| `PUT`    | `/api/orders/{order_id}/cancel`             | Cancel an unshipped Order        | `200 OK`         |
| `DELETE` | `/api/orders/{order_id}`                    | Delete an Order and its Items   | `204 No Content` |
| `POST`   | `/api/orders/{order_id}/items`              | Add an Item to an Order         | `201 Created`    |
| `GET`    | `/api/orders/{order_id}/items`              | List all Items in an Order      | `200 OK`         |
| `GET`    | `/api/orders/{order_id}/items/{item_id}`    | Read an Item from an Order      | `200 OK`         |
| `PUT`    | `/api/orders/{order_id}/items/{item_id}`    | Update an Item in an Order      | `200 OK`         |
| `DELETE` | `/api/orders/{order_id}/items/{item_id}`    | Delete an Item from an Order    | `204 No Content` |

### Error responses

Errors are returned as JSON with `status`, `error`, and `message` fields, for example:

```json
{"status": 404, "error": "Not Found", "message": "404 Not Found: Order with id [123] was not found"}
```

| Status                       | When                                                              |
| ---------------------------- | ----------------------------------------------------------------- |
| `400 Bad Request`            | The request body is missing fields or contains invalid data       |
| `404 Not Found`              | The Order or Item does not exist                                  |
| `405 Method Not Allowed`     | The HTTP method is not supported on the URI                       |
| `409 Conflict`               | The Order's status does not allow it to be modified               |
| `415 Unsupported Media Type` | A request body was sent without `Content-Type: application/json`  |
| `500 Internal Server Error`  | An unexpected server error occurred                               |
| `503 Service Unavailable`    | The service is temporarily unavailable                            |

For 5xx errors the `message` is a generic `"An unexpected error occurred."` (or
`"The service is temporarily unavailable."` for 503) so that internal details are
not exposed.

### Request IDs

Every response, including errors, carries an `X-Request-ID` header. If the client
sends an `X-Request-ID` header it is echoed back; otherwise the service generates a
UUID.

### Admin page

Look up an order by ID, then use **Cancel order** in its details to invoke the
existing cancellation action. Only `NEW` orders can be cancelled. The page shows
the service's result and the returned `CANCELLED` status; the same order ID,
customer, items and subtotal remain available when looked up again. Cancellation
and save/delete controls share a lock with lookup while any order request is pending.
A failed lookup, save, delete or cancellation clears the selected record so stale
details cannot be changed.

`GET /` returns **200 OK** with the Orders admin page as HTML. The page calls the REST
API routes below.

### Swagger documentation

Open **<http://localhost:8080/apidocs/>** for the interactive Swagger UI
(`/apidocs` without the slash redirects there), or fetch
`GET /api/swagger.json` for the OpenAPI 2.0 specification. Use the service's actual
host and port when running it elsewhere. The admin page remains at `GET /`.

The API follows the [course Swagger lab](https://github.com/nyu-devops/lab-flask-restplus-swagger):
[service/routes.py](service/routes.py) declares the RESTX API, its `orders`
namespace, input/output schemas, and collection, individual-resource and action
classes. The namespace includes nested order items under the shared `/api`
prefix. Validation, serialized values, status codes and database behavior remain compatible.
[service/common/api.py](service/common/api.py) keeps errors routed through the
existing Flask handlers so their JSON envelope, request IDs and HTTP headers are
preserved. Schema declarations document requests and responses; business-model
validation remains authoritative.

### Create an order

```bash
curl -i -X POST http://localhost:8080/api/orders \
  -H "Content-Type: application/json" \
  -d '{"customer_id": 42, "items": [{"product_id": 789, "quantity": 2, "unit_price": 12.50}]}'
```

`POST /api/orders` creates a new Order, along with any `items` included in the body.
`status` defaults to `NEW` when omitted.

- **201 Created:** The body contains the new Order (including its `id`, computed
  `subtotal`, and Items), and the `Location` header holds the Order's URI,
  e.g. `http://localhost:8080/api/orders/123`.
- **400 Bad Request:** `customer_id` is missing or not an integer, `status` is not
  a valid value, or an Item is invalid.
- **415 Unsupported Media Type:** The `Content-Type` is not `application/json`.

### List all orders

```bash
curl -i http://localhost:8080/api/orders
```

`GET /api/orders` returns **200 OK** with an array of every Order, each including its
Items. Returns `[]` when there are no Orders.

To list only one customer's Orders, add the `customer_id` query string:

```bash
curl -i "http://localhost:8080/api/orders?customer_id=42"
```

- **200 OK:** An array of the customer's Orders, or `[]` if they have none.
- **400 Bad Request:** `customer_id` is not an integer.

Use `status` to filter by `NEW`, `SHIPPED`, `DELIVERED`, or `CANCELLED`
(case-insensitive). Combine it with `customer_id` to match both filters:

```bash
curl -i "http://localhost:8080/api/orders?status=NEW"
curl -i "http://localhost:8080/api/orders?customer_id=42&status=new"
```

Matching Orders use the same JSON array format, including Items. No matches
return `200 OK` with `[]`; omitting filters returns all Orders. Invalid statuses
(including empty values), unsupported parameters, and repeated parameters return
`400 Bad Request` using the standard JSON error response.

### Read an order

```bash
curl -i http://localhost:8080/api/orders/123
```

`GET /api/orders/{order_id}` returns **200 OK** with the Order and all of its Items:

```json
{
  "id": 123,
  "customer_id": 42,
  "status": "NEW",
  "subtotal": 25.0,
  "created_at": "2026-10-20T14:30:00",
  "updated_at": "2026-10-20T14:30:00",
  "items": [
    {"id": 456, "order_id": 123, "product_id": 789, "quantity": 2, "unit_price": 12.5, "line_total": 25.0}
  ]
}
```

If the Order does not exist, the endpoint returns **404 Not Found**. Reading an
Order does not modify it.

### Update an order

```bash
curl -i -X PUT http://localhost:8080/api/orders/123 \
  -H "Content-Type: application/json" \
  -d '{"customer_id": 42, "status": "SHIPPED"}'
```

`PUT /api/orders/{order_id}` updates an existing Order. The body must include
`customer_id`. If `status` is omitted, the Order keeps its current status. If
`items` is included, it replaces the Order's current Items; otherwise the existing
Items are kept.

- **200 OK:** The body contains the updated Order.
- **400 Bad Request:** `customer_id` is missing or not an integer, `status` is not
  a valid value, or an Item is invalid. The Order is left unchanged.
- **404 Not Found:** The Order does not exist.
- **415 Unsupported Media Type:** The `Content-Type` is not `application/json`.

### Cancel an order

```bash
curl -i -X PUT http://localhost:8080/api/orders/123/cancel
```

`PUT /api/orders/{order_id}/cancel` is a stateful Action. It requires no request body
or `Content-Type` header.

- **200 OK:** A `NEW` Order is saved with status `CANCELLED`, and the response
  contains the updated Order. Its identity, customer, creation timestamp, Items,
  and subtotal are preserved, and other Orders are unaffected. Empty Orders can
  also be cancelled.
- **200 OK:** Repeating the action on an already `CANCELLED` Order returns it
  unchanged, including its `updated_at` timestamp.
- **409 Conflict:** A `SHIPPED` or `DELIVERED` Order cannot be cancelled. The
  response uses the common JSON error format, and the Order is unchanged.
- **404 Not Found:** The Order does not exist. The response uses the common JSON
  error format.

### Delete an order

```bash
curl -i -X DELETE http://localhost:8080/api/orders/123
```

- **204 No Content:** The Order and all associated Items are deleted in the same
  database transaction. The response body is empty. Empty Orders can also be
  deleted. Other Orders and their Items are unaffected.
- DELETE is idempotent: if the Order does not exist (for example, it was already
  deleted), the service also returns **204 No Content** and nothing is changed.

### Add an item to an order

```bash
curl -i -X POST http://localhost:8080/api/orders/123/items \
  -H "Content-Type: application/json" \
  -d '{"product_id": 789, "quantity": 2, "unit_price": 12.50}'
```

`POST /api/orders/{order_id}/items` adds an Item to the Order and recomputes the
Order's `subtotal`. The body must contain `product_id`, `quantity`, and
`unit_price`; the read-only fields `id`, `order_id`, and `line_total` must not be
sent.

- **201 Created:** The body contains the new Item, and the `Location` header holds
  the Item's URI, e.g. `http://localhost:8080/api/orders/123/items/456`.
- **400 Bad Request:** A field is missing or invalid, or a read-only field was sent.
- **404 Not Found:** The Order does not exist.
- **409 Conflict:** The Order's status is not `NEW`, so it can no longer be modified.
- **415 Unsupported Media Type:** The `Content-Type` is not `application/json`.

### List all items in an order

```bash
curl -i http://localhost:8080/api/orders/123/items
```

`GET /api/orders/{order_id}/items` returns **200 OK** with an array of all Items
belonging to that Order. Existing Orders with no Items return `[]`. Missing Orders
return **404 Not Found**. Listing Items does not change any data or include Items
belonging to other Orders.

### Read an item from an order

```bash
curl -i http://localhost:8080/api/orders/123/items/456
```

`GET /api/orders/{order_id}/items/{item_id}` returns **200 OK** with the Item:

```json
{"id": 456, "order_id": 123, "product_id": 789, "quantity": 2, "unit_price": 12.5, "line_total": 25.0}
```

If the Order or Item does not exist, or the Item belongs to a different Order,
the endpoint returns **404 Not Found**. Reading an Item does not modify its Order
or any Items.

### Update an item in an order

```bash
curl -i -X PUT http://localhost:8080/api/orders/123/items/456 \
  -H "Content-Type: application/json" \
  -d '{"quantity": 3}'
```

`PUT /api/orders/{order_id}/items/{item_id}` partially updates an Item. Only
`quantity` and/or `unit_price` may be sent; fields not supplied keep their current
values, and `line_total` and the Order's `subtotal` reflect the new values.

- **200 OK:** The body contains the updated Item.
- **400 Bad Request:** The body is empty or not a JSON object, contains an
  immutable field (`id`, `order_id`, `product_id`) or an unknown field, or has an
  invalid `quantity` or `unit_price`.
- **404 Not Found:** The Order or Item does not exist, or the Item belongs to a
  different Order.
- **415 Unsupported Media Type:** The `Content-Type` is not `application/json`.

### Delete an item from an order

```bash
curl -i -X DELETE http://localhost:8080/api/orders/123/items/456
```

- **204 No Content:** Only the specified Item belonging to this Order is deleted,
  and the response body is empty. The Order, its remaining Items, and other Orders
  are preserved. The Order's computed `subtotal` reflects the remaining Items.
  Deleting the last Item leaves an empty Order with a subtotal of zero.
- DELETE is idempotent: if the Order or Item does not exist, or the Item belongs
  to a different Order, the service also returns **204 No Content** and nothing is
  changed. Repeated deletion also returns 204.

## Contents

The project contains the following:

```text
.gitignore          - this will ignore vagrant and other metadata files
.flaskenv           - Environment variables to configure Flask
.gitattributes      - File to fix Windows CRLF issues
.devcontainer/      - Folder with support for VSCode Remote Containers
.tekton/            - Tekton CD pipeline and workspace for OpenShift
dot-env-example     - copy to .env to use environment variables
Pipfile             - Pipenv list of Python libraries required by your code

service/                     - service python package
├── __init__.py              - package initializer
├── config.py                - configuration parameters
├── routes.py                - RESTX resources, namespace and Swagger schemas
├── static                   - Orders admin page
│   ├── index.html           - admin page HTML
│   ├── css                  - Bootstrap styles
│   └── js/orders.js         - admin page behavior
├── models                   - business models package
│   ├── __init__.py          - package initializer
│   ├── persistent_base.py   - shared database persistence methods
│   ├── order.py             - Order model
│   └── item.py              - Item model
└── common                   - common code package
    ├── api.py               - RESTX integration preserving Flask error handling
    ├── cli_commands.py      - Flask command to recreate all tables
    ├── error_handlers.py    - HTTP error handling code
    ├── log_handlers.py      - logging setup code
    └── status.py            - HTTP status constants

tests/                       - test cases package
├── __init__.py              - package initializer
├── factories.py             - Factory for testing with fake objects
├── test_cli_commands.py     - test suite for the CLI
├── test_error_handlers.py   - test suite for the error handlers
├── test_order.py            - test suite for the Order model
├── test_item.py             - test suite for the Item model
├── test_restx.py            - Swagger documentation and RESTX HTTP contracts
└── test_routes.py           - test suite for service routes

features/                    - BDD tests for the admin page
├── environment.py           - starts and closes the browser
├── orders.feature           - admin page scenarios
├── cancel_order.feature     - cancellation and retained-record scenarios
└── steps
    ├── web_steps.py         - create and lookup Selenium steps
    └── cancel_order_steps.py - cancellation Selenium steps
```

## License

Copyright (c) 2016, 2025 [John Rofrano](https://www.linkedin.com/in/JohnRofrano/). All rights reserved.

Licensed under the Apache License. See [LICENSE](LICENSE)

This repository is part of the New York University (NYU) masters class: **CSCI-GA.2820-003 DevOps and Agile Methodologies** created and taught by [John Rofrano](https://cs.nyu.edu/~rofrano/), Adjunct Instructor, NYU Courant Institute, Graduate Division, Computer Science, and NYU Stern School of Business.

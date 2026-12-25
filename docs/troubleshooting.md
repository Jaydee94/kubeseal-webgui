# Troubleshooting

Common problems and how to diagnose them. Each entry links to the relevant
section of the other docs.

## Auto-fetch certificate fails on startup

The API container logs an error like
`Failed to fetch the certificate from controller '...' in namespace '...' (exit code 1): cannot find sealed-secrets controller`
or hangs in `CrashLoopBackOff` shortly after start.

Most common causes:

- **Controller name or namespace mismatch.** Confirm with
  `kubectl get deploy -A | grep sealed-secrets` that the Sealed Secrets
  controller deployment name and namespace match your `sealedSecrets.controllerName`
  and `sealedSecrets.controllerNamespace` values.
- **Default mismatch.** The API code defaults the controller namespace to
  `sealed-secrets`, but the Helm chart sets it to `kube-system`. If you set
  `KUBESEAL_AUTOFETCH=true` directly (without going through the chart), make
  sure you also set `KUBESEAL_CONTROLLER_NAMESPACE` to the right value.
- **Missing RBAC.** If you set `customServiceAccountName`, the service
  account must be able to talk to the Sealed Secrets controller. Use the
  bundled `ServiceAccount` (leave `customServiceAccountName` empty) or grant
  equivalent permissions yourself.

See [configuration.md](configuration.md#sealed-secrets-controller).

## "Failed to fetch namespaces. HTTP 500 - Can't get namespaces from cluster."

The API may not list the namespaces of the cluster, usually because the
chart's `ClusterRole` could not be installed (e.g. as an OpenShift project
admin) or a `customServiceAccountName` lacks `list` on `namespaces`. The API
log shows the `403` from the Kubernetes API.

Sealing works without the list: tick "Namespace does not exist yet" and type
the namespace. To make that the normal mode, without the error, set

```bash
--set enableNamespaceListing=false
```

The namespace is then always typed in. See
[configuration.md](configuration.md#service-account-and-rbac).

## "Failed to fetch the clusters", and Encrypt stays disabled

Several clusters are configured (`sealedSecrets.certs`), but the UI could not
ask the API which ones (`GET /clusters`). Sealing is blocked then: the API
would use its first cluster, without the UI showing which one. Check the API
log and reload the page. With an own nginx server block
(`ui.extraVolumeMounts`), make sure it passes `/clusters` on to the API like
[`ui/nginx-default.conf`](../ui/nginx-default.conf) does.

An installation with one cluster never asks for clusters and cannot show this
error.

## "Unknown cluster" when sealing, or the API does not start with several clusters

`POST /secrets` only accepts the cluster names of `sealedSecrets.certs`; the
error lists the known ones. If the API does not start, its log says what is
wrong with the cluster list (a duplicate name, a missing `cert`, a certificate
file that does not exist). The chart refuses most of these already when it is
rendered. See [configuration.md](configuration.md#several-clusters).

A certificate of the wrong cluster seals without an error and fails only when
the secret is deployed (the controller logs that it cannot decrypt it).
Compare the SHA-256 fingerprint the UI shows for the cluster with the one of
the cluster's own certificate. Fetch it from that cluster, not from the
current kubectl context:

```bash
kubeseal --context <context-of-that-cluster> --fetch-cert \
  --controller-name <name> --controller-namespace <namespace> \
  | openssl x509 -noout -fingerprint -sha256
```

## `kubeseal binary not found` or 500 errors on `POST /secrets`

The API expects `kubeseal` at `KUBESEAL_BINARY`. In the published container
image this is `/kubeseal-webgui/bin/kubeseal`, baked in by `Dockerfile.api`. If you run the
API outside the container, you must install `kubeseal` locally and either:

- Place it at `/kubeseal-webgui/bin/kubeseal`, or
- Set `KUBESEAL_BINARY` to the actual path before starting the API.

See [development.md](development.md#api-python--fastapi).

## UI loads but says "API unreachable"

The browser fetches `config.json` at startup to discover the API URL. If
`api.url` is wrong, the SPA cannot reach the API.

- If you access the UI via an ingress, set `api.url` to the **public** URL
  the browser uses, not the in-cluster service name.
- Inside a single-pod deployment, the UI's nginx reverse-proxies API paths
  to `localhost:5000` automatically, so `api.url` only needs to match the
  public hostname.

See [configuration.md](configuration.md#ui-configuration).

## Sealing a file fails with "HTTP 413"

Something between the browser and the API rejects the request as too large.
Files are sent base64-encoded, which makes them a third larger: a file of
1 MB, the most the UI accepts, becomes a request of about 1.4 MB.

The UI container accepts requests up to 2 MB, but an ingress in front of it
has a limit of its own. For ingress-nginx it is 1 MB by default; raise it with
an annotation:

```yaml
ingress:
  annotations:
    nginx.ingress.kubernetes.io/proxy-body-size: 2m
```

Several files in one secret count together. Kubernetes limits a Secret to
1 MiB in total, so larger ones have to be split anyway.

## Ingress returns 502

The pod has both UI and API containers. If only one of them is `Ready`, the
service has no healthy endpoint.

```bash
kubectl describe pod -n <namespace> -l app=kubeseal-webgui
```

Look for:

- The API container failing to fetch the certificate (see above).
- The UI container not serving the expected `config.json` (check that the
  chart's ConfigMap contains the right `api.url`).

## OpenShift Route TLS mismatch

If the browser shows a certificate warning or you see HTTP/HTTPS confusion:

- `route.tls.enabled` controls whether the route terminates TLS at all.
- `route.tls.termination` must match what the upstream service expects.
  `edge` (the default) is correct for the bundled UI container, which speaks
  plain HTTP on port 8080.
- Make sure `api.url` uses the same scheme (`https://`) as the route, or
  the browser will block mixed content.

See [configuration.md](configuration.md#openshift-route).

## Pod rejected with `CreateContainerConfigError` or SCC-related admission errors

The chart sets a default `securityContext`/`containerSecurityContext` on the
pod and both containers. On OpenShift, the `restricted`/`restricted-v2` SCC
assigns its own `runAsUser`/`fsGroup`/`seLinuxOptions` from a
namespace-scoped range and can reject (or conflict with) a chart-supplied
one in some cluster configurations.

Disable the chart's own security context and let OpenShift's SCC fully own
it instead:

```bash
--set securityContext.enabled=false --set containerSecurityContext.enabled=false
```

See [configuration.md](configuration.md#security-context).

## UI container does not start: `Address family not supported`

On nodes with IPv6 disabled in the kernel (for example `ipv6.disable=1` on
the kernel command line) nginx cannot open its IPv6 listener, and the `ui`
container never becomes ready. Its log shows one of:

```text
[emerg] socket() [::]:8080 failed (97: Address family not supported by protocol)
[emerg] bind() to [::]:8080 failed (99: Cannot assign requested address)
```

Let the UI listen on IPv4 only:

```bash
--set ui.ipv6.enabled=false
```

This needs a UI image newer than 4.17.0. Outside the chart, mount an empty
directory over `/etc/nginx/listen.d` (e.g. `docker run --tmpfs
/etc/nginx/listen.d ...`): the IPv6 listener is the only file in it.

## Mock mode not engaging

If you set `MOCK_ENABLED=true` but the API still tries to talk to a real
cluster:

- The variable must be set **at process start**, not later. Restart the API.
- It is a boolean: `true`, `t`, `1`, `yes`, `y` and `on` (in any case) switch
  it on, `false`, `f`, `0`, `no`, `n` and `off` leave it off. Any other value
  stops the API at startup.

See [architecture.md](architecture.md#mock-mode).

## Where to find logs

```bash
kubectl logs -n <namespace> -l app=kubeseal-webgui -c api
kubectl logs -n <namespace> -l app=kubeseal-webgui -c ui
```

API log level is controlled by `api.loglevel` (default `INFO`). At startup the
API logs its effective settings (kubeseal version, binary and certificate
path, auto-fetch and mock mode). `DEBUG` additionally logs every kubeseal
invocation and one line per sealed key. Set `api.logformat: json` to get one
JSON object per line instead of text.

Cleartext secret values are never logged, at any level -- only secret names,
key names, namespaces and scopes.

Successful health probes (`GET /` from the kubelet) are left out of both
access logs; failing probes are logged.

### Following one request through all logs

Every request gets a request id. nginx generates it, writes it to its access
log (`request_id=...`), forwards it to the API as `X-Request-ID`, and the API
puts it in brackets into every log line of that request:

```text
# ui container
10.0.0.7 - - [...] "POST /secrets HTTP/1.1" 500 ... rt=0.041 urt=0.040 request_id=b3b50e39bc11f16ccbb286a000374417
# api container
... - kubeseal-webgui - ERROR - [b3b50e39bc11f16ccbb286a000374417] - Failed to seal secret 'foo' in namespace 'bar' with scope 'strict'.
```

The UI shows the same id in its error message (`... - request id b3b5...`), so
a user can report it and you can grep for it:

```bash
kubectl logs -n <namespace> -l app=kubeseal-webgui --all-containers | grep <request-id>
```

`rt` is the total request time seen by nginx, `urt` the time spent waiting for
the API.

### Browser console

The UI logs to the browser console with the prefix `[kubeseal-webgui]`:
failed requests (method, URL, HTTP status, duration, request id) and
unexpected errors. Request bodies and secret values are never logged. For
per-request debug output run this in the browser console and reload:

```js
localStorage.setItem("kubeseal-webgui:loglevel", "debug")
```

Valid levels are `debug`, `info` (default), `warn`, `error` and `silent`.

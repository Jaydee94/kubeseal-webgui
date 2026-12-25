# Installation

This guide walks through deploying kubeseal-webgui to a Kubernetes cluster using
the bundled Helm chart.

For local development on your laptop, see [development.md](development.md).
For a full list of tunable values, see [configuration.md](configuration.md).

## Prerequisites

- A Kubernetes cluster (1.25 or newer).
- The [Bitnami Sealed Secrets controller](https://github.com/bitnami/sealed-secrets)
  already installed in the cluster. kubeseal-webgui does not install the
  controller itself; it only encrypts secrets against the controller's public
  certificate.
- [Helm 3.8 or newer](https://helm.sh/docs/intro/install/) (required for the OCI
  installer).
- `kubectl` configured for the target cluster.
- An ingress controller (for `Ingress`) or OpenShift (for `Route`) if you want
  to expose the UI outside the cluster.

## Install with Helm (OCI)

The chart is published as an OCI artifact to the GitHub Container Registry:

```bash
helm install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui \
  --create-namespace \
  --set sealedSecrets.autoFetchCert=true
```

`autoFetchCert` fetches the certificate from the controller
`sealed-secrets-controller` in `kube-system`. If yours is named differently,
set `sealedSecrets.controllerName` and `sealedSecrets.controllerNamespace`.
Without a certificate the chart refuses to install, see
[Sealed-Secrets certificate](#sealed-secrets-certificate).

This deploys both containers (UI + API) into a single pod behind a `ClusterIP`
service. To reach the UI from outside the cluster, enable an ingress route or
an OpenShift route as shown below.

### With an Ingress

```bash
helm install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui --create-namespace \
  --set ingress.enabled=true \
  --set ingress.hostname=kubeseal-webgui.example.com \
  --set api.url=https://kubeseal-webgui.example.com \
  --set sealedSecrets.autoFetchCert=true
```

The `api.url` value is baked into the UI's `config.json` ConfigMap and tells
the browser where to reach the API. It must match the public URL the user types
into their browser.

To enable TLS, set `ingress.tls.enabled=true` and point `ingress.tls.secretName`
at a TLS secret that already exists in the release namespace.

### Under a path prefix

To share a hostname with another application, serve the UI under a path, e.g.
`https://apps.example.com/kubeseal-webgui/`:

```bash
helm install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui --create-namespace \
  --set ingress.enabled=true \
  --set ingress.hostname=apps.example.com \
  --set ingress.path=/kubeseal-webgui \
  --set api.url=https://apps.example.com/kubeseal-webgui \
  --set sealedSecrets.autoFetchCert=true
```

- `api.url` includes the path. It may also be empty (`--set api.url=""`): the
  UI then calls the API relative to its own address, which is always right
  when UI and API are served together as by this chart.
- The prefix is made of the characters `A-Z a-z 0-9 . _ ~ -`, one or more
  path segments (`/tools/kubeseal-webgui` works too). Rendering fails for
  anything else, for `.` and `..` segments, and for a prefix that ends like a
  path the UI serves itself: `/secrets`, `/namespaces`, `/config`, `/docs`,
  `/openapi.json`, `/config.json`, `/index.html`, `/favicon.ico`,
  `/favicon.svg`, `/sealed-secrets/<name>` or `/assets/<name>` (so
  `/team/config` is rejected, `/team-config` is fine). A prefix ending in
  `/clusters` still renders, for releases that already use one, but open it
  with the trailing slash: without it, the request reaches the API.
- No rewrite annotation is needed: the UI's nginx accepts requests with and
  without the prefix. An ingress or gateway that strips the prefix (e.g.
  `nginx.ingress.kubernetes.io/rewrite-target`, a Traefik `StripPrefix`
  middleware or a Gateway API `URLRewrite` filter) works as well. Only then,
  a request for the prefix without trailing slash (`/kubeseal-webgui`) is
  redirected by the page itself, after the browser has already asked the
  host's root for the page's stylesheet and script; these requests fail
  harmlessly.
- On OpenShift, set `route.path` instead of `ingress.path`.

### On OpenShift (Route)

```bash
helm install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui --create-namespace \
  --set route.enabled=true \
  --set api.url=https://kubeseal-webgui.apps.example.com \
  --set sealedSecrets.autoFetchCert=true
```

Leave `route.hostname` empty to let OpenShift assign a hostname from the
default apps subdomain.

The chart's default `securityContext`/`containerSecurityContext` are usually
compatible with OpenShift's `restricted`/`restricted-v2` SCC as-is, but if
your SCC setup rejects them (or you'd rather let OpenShift's own admission
controller fully own `runAsUser`/`fsGroup`/`seLinuxOptions`), add
`--set securityContext.enabled=false --set containerSecurityContext.enabled=false`
to disable the chart-supplied ones. See
[configuration.md#security-context](configuration.md#security-context) for
details.

## Sealed-Secrets certificate

The API needs the controller's public certificate to encrypt secrets. There
are two ways to provide it.

### Option A: Auto-fetch from the controller

```bash
helm install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui --create-namespace \
  --set sealedSecrets.autoFetchCert=true \
  --set sealedSecrets.controllerName=sealed-secrets-controller \
  --set sealedSecrets.controllerNamespace=kube-system
```

The API container fetches the certificate from the controller on startup. Make
sure `controllerName` and `controllerNamespace` match the actual deployment of
your Sealed Secrets controller.

This needs `get` on the controller's Service and on its `services/proxy`. The
Sealed Secrets chart grants both to all authenticated accounts by default
(`rbac.serviceProxier`); this chart does not grant them. If you have narrowed
that down, add the ServiceAccount of kubeseal-webgui to
`rbac.serviceProxier.subjects`, or use option B. Without access the API does
not start.

### Option B: Provide the certificate manually

If the API may not access the controller, fetch the certificate yourself and pass it inline:

```bash
kubeseal --fetch-cert \
  --controller-name sealed-secrets-controller \
  --controller-namespace kube-system \
  > kubeseal-cert.pem

helm install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui --create-namespace \
  --set-file sealedSecrets.cert=kubeseal-cert.pem
```

The chart renders the certificate into a ConfigMap mounted at
`/kubeseal-webgui/cert/kubeseal-cert.pem` inside the API container.

### Several clusters

Every cluster has its own controller and so its own certificate: a value
sealed for one cluster cannot be unsealed in another. To seal for several
clusters from one installation, list them with their certificates in a values
file (`--set-file` cannot pass a list), e.g. `clusters-values.yaml`:

```yaml
sealedSecrets:
  autoFetchCert: true
  certs:
    - name: acc
      inCluster: true # the cluster of this release; its certificate is auto-fetched
    - name: prod
      cert: |
        -----BEGIN CERTIFICATE-----
        ...
```

Install with it, or apply it to an existing release:

```bash
helm upgrade --install kubeseal-webgui \
  oci://ghcr.io/jaydee94/kubeseal-webgui/charts/kubeseal-webgui \
  --namespace kubeseal-webgui --create-namespace \
  -f clusters-values.yaml
```

The pod is restarted whenever the list or a certificate changes.

The UI then shows a cluster selector, the first entry being preselected. The
namespaces and existing SealedSecrets can only be read from the `inCluster`
cluster; for the others the namespace is typed in. The full reference is in
[configuration.md](configuration.md#several-clusters).

## Verifying the install

```bash
kubectl get pods -n kubeseal-webgui
```

Once the pod is `Ready`, port-forward and ask the API for its configuration:

```bash
kubectl port-forward -n kubeseal-webgui svc/kubeseal-webgui 8080:8080
curl http://localhost:8080/config
# {"kubesealVersion":"0.41.2"}
```

`http://localhost:8080/` is the UI.

If you enabled an ingress or route, open the configured hostname in a browser.

## Upgrading

New versions are released regularly, usually a small patch release every
Sunday. Re-run `helm upgrade` with the same values file to update; see
[releases.md](releases.md) for what a patch release contains, how to read the
release notes, and how to pin or roll back a version.

### "no sealing certificate" when upgrading

Older chart versions had an example certificate as the default of
`sealedSecrets.cert`. An installation that set neither a certificate nor
`autoFetchCert` sealed with it, and its controller cannot unseal the result.
Set one of them now, and seal the affected secrets again.

### Changing values without a new version

Most settings reach the containers through a ConfigMap, which a running pod
does not pick up. If `helm upgrade` changes only such a value, restart the pod
yourself:

```bash
kubectl rollout restart deployment -n <namespace> -l release=<release-name>
```

This applies to `sealedSecrets.cert`, `displayName`, `defaultScope`,
`enableNamespaceListing`, `enableExistingSealedSecretLoading`, `api.loglevel`
and `api.logformat`. It matters most for `sealedSecrets.cert`: without the
restart the API keeps sealing with the old certificate, and no error is shown.

`sealedSecrets.cert` is only used when `sealedSecrets.autoFetchCert` is `false`
and `sealedSecrets.certs` is empty; otherwise changing it has no effect. A
changed `sealedSecrets.certs` restarts the pod by itself.

With `sealedSecrets.autoFetchCert=true` the certificate is fetched at start-up,
so the same command also fetches a new one.

## Uninstalling

```bash
helm uninstall kubeseal-webgui --namespace kubeseal-webgui
```

This removes all Kubernetes objects created by the chart. The namespace is
not deleted automatically.

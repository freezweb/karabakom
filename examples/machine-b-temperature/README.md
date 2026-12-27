# Machine B current temperature provider

This synthetic OpenAPI example describes one current reading, in degrees Celsius.
It is separate from signed fixtures and does not contact the example service.
The operation accepts `{"machineId":"Machine-B"}` and describes a response such
as `{"temperatureCelsius":42.5}`. A line identifier such as `Line-B` does not
match the machine identifier pattern. The document describes the operation; it
does not implement or execute it.

## Offline verification

From the repository root with Python 3.11 or later:

```sh
python -B -m unittest discover -s examples/machine-b-temperature -p "test_*.py" -v
```

The test runs the existing provider CLI with a mocked HTTPS connection. It checks
the POST to `/api/v1/registrations/openapi`, the original document bytes and
source, and the saved receipt. It also checks rejection of an invalid source
type before transport and the machine identifier schema. No server, credentials
or network is needed. The synthetic response is HTTP 202 with status `ADMITTED`;
the receipt records the registration ID, provider, composition, document digest,
received time and location.

## Submit to an authorized installation

`openapi-source.json` illustrates the installed ContractSource: its UUID and
configuration must match the administrator's source, and its format and adapter
must match the installed OpenAPI 3.1.1 adapter version. Replace the illustrative
descriptor with the exact installed descriptor. The example server URL identifies
the described service and is not the registration endpoint.

Have the installation supply `KB_ORIGIN` (HTTPS registry origin),
`KB_COMPOSITION` (installed composition digest), `KB_TOKEN` (short-lived
provider token), and optionally `KB_CA_FILE` (trusted PEM bundle). The provider
needs registration:submit and integration:read/write grants and the matching
source assignment. Keep tokens out of files and command history.

Persist the original document, source, revision, key and a new attempt UUID
privately before submission. The following POSIX example assumes those values
have been prepared for the installation. Use a fresh private receipt path.

```sh
umask 077
R=$(mktemp -d) || exit 1
python libraries/karabakom-provider-python/example.py openapi \
  examples/machine-b-temperature/openapi.json machine-b-v1 "$R/registration.receipt" \
  --source examples/machine-b-temperature/openapi-source.json \
  --revision 1 --attempt "$SAVED_ATTEMPT_UUID"
```

Install the SDK as described in the [provider README](../../libraries/karabakom-provider-python/README.md).
Move the receipt to protected durable storage outside version control. After
uncertain delivery, reconcile using the same key, attempt, revision and original
bytes with a new receipt path. Do not silently start a new registration.

A receipt confirms submission only. Review and approval, publication of the
canonical offering, and runtime registration and heartbeat are separate steps.
The service must advertise exact published revisions before runtime discovery
can establish availability. See the [integration guide](../integration/README.md).

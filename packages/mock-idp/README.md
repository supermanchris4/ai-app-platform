# ai-app-platform: the mock identity provider

This package is a local OpenID Connect provider that stands in for the internal and external issuers on developers' machines, so an application's API signs people in and validates tokens through the same code as in AWS. It implements the mock identity provider in the template's `11-local-development.md`. **It is never deployed.** Each issuer generates a new key pair at start-up; no key is stored.

Each issuer, at `/internal` and `/external`, serves discovery and signing keys, a sign-in page to choose one of its synthetic people and their roles, the authorisation code exchange with PKCE, sign-out, and `/test-token`, which signs an access token for the subject, permissions and token type in the request body.

## The application's permissions, roles and people

The provider holds no application's permissions, roles or people. Each application supplies a file, and the provider refuses to start without it:

```json
{
  "internal_permissions": ["example.read", "example.write"],
  "external_permissions": ["account.view"],
  "system_permissions": ["system.example.read"],
  "roles": [
    {
      "name": "Example officer",
      "issuer": "internal",
      "permissions": ["example.read", "example.write"]
    },
    {
      "name": "Account holder",
      "issuer": "external",
      "permissions": ["account.view"]
    }
  ],
  "people": [
    {
      "oid": "00000000-0000-4000-8000-000000000001",
      "name": "Olive Officer",
      "issuer": "internal",
      "roles": ["Example officer"]
    }
  ]
}
```

The file follows the template's `50-auth.md`, and the provider refuses what Entra ID would not allow:

- **Permissions are internal, external or system.** System permissions, and only they, start with `system.`, and they are used only in test tokens.
- **A role is a named set of permissions for one issuer**, the local stand-in for an Entra ID group assigned those permissions. It holds only that issuer's permissions.
- **A person signs in through one issuer** and holds roles of that issuer. Any number of people can hold the same role, and a person can hold several. Their token's `roles` claim carries every permission of each role, as Entra ID gives a group's members. A person may also have a `permissions` list for a case that is not a job role, holding only that issuer's permissions.

People are synthetic, never real. Each issuer's sign-in page offers only its own people and roles, and ticking roles replaces the person's own roles for that sign-in. A test token from an issuer carries only that issuer's or system permissions. [`example-permissions-and-people.json`](example-permissions-and-people.json) is a complete example, which the tests use.

## Settings

| Variable                    | What it is                                                                                       | Default                 |
| --------------------------- | ------------------------------------------------------------------------------------------------ | ----------------------- |
| `MOCK_IDP_CONFIG`           | The path of the permissions and people file in the container                                     | None: required          |
| `MOCK_IDP_ISSUER_URL`       | The address the API reaches the provider on, used for the issuer and the endpoints the API calls | `http://mock-idp:9000`  |
| `MOCK_IDP_BROWSER_URL`      | The address the browser reaches the provider on, for the sign-in and sign-out pages              | `http://localhost:9000` |
| `MOCK_IDP_DEFAULT_AUDIENCE` | The audience of test tokens when a request names none: the API's client ID                       | `local-internal-app`    |

## Using it

`{platform-owner}` stands for the owner of this repository, in lower case ([README](../../README.md#packages)).

The image is `ghcr.io/{platform-owner}/ai-app-platform-mock-idp`, public, so it pulls with no credential. Each release is tagged with its version, such as `0.1.0`; the release notes give its digest, which an application pins as it pins every other image. In an application's Compose file:

```yaml
mock-idp:
  image: ghcr.io/{platform-owner}/ai-app-platform-mock-idp:0.1.0@sha256:{digest from the release notes}
  ports:
    - "9000:9000"
  environment:
    MOCK_IDP_CONFIG: /config/mock-idp.json
  volumes:
    - ./mock-idp.json:/config/mock-idp.json:ro
```

## Developing

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
docker build --tag mock-idp:local .
```

On a network that inspects encrypted traffic and re-signs it with its own root certificate, the build cannot download packages until it is given the machine's full certificate bundle as the optional `corporate_ca` secret:

```bash
docker build --secret id=corporate_ca,src=/etc/ssl/certs/ca-certificates.crt --tag mock-idp:local .
```

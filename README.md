# ProofHire

ProofHire is a Flask application with a browser UI and a separate ProofScore evidence-analysis service. The web process accepts candidate submissions and queues scoring work; the engine reads public repository metadata from the exact GitHub URL submitted, extracts repository signals, and applies the transparent rubric in `engine/rubric.py`. Production accounts, evidence, scores and certificate-file bytes are stored in PostgreSQL; local development can still use SQLite.

**Live demo:** [proofhire-web-lm31.onrender.com](https://proofhire-web-lm31.onrender.com)

The refreshed landing and sign-in page features a clear handshake brand mark, a technical dark-green visual style, and distinct icons for candidates, recruiters, and administrators.

## Local development

Install Python 3.12 or newer. For the app and rubric scorer, install the runtime packages:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-runtime.txt
python run_all.py
```

Open `http://127.0.0.1:5000`. There are no pre-created demo users: create a candidate or recruiter account with the registration page. Google and Apple buttons appear after their client ID and secret have been configured. OAuth callbacks for local HTTP work only where the provider permits the registered local redirect URI; Apple web sign-in requires a public HTTPS domain.

## Google and Apple sign-in

Register these exact redirect URIs with the identity providers:

* Google: `https://YOUR_DOMAIN/api/auth/oauth/google/callback`
* Apple: `https://YOUR_DOMAIN/api/auth/oauth/apple/callback`

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` for Google. For Apple, set `APPLE_CLIENT_ID` to the web Services ID and `APPLE_CLIENT_SECRET` to the generated Sign in with Apple client-secret JWT. Apple also requires a Services ID associated with an enabled App ID and the website domain and return URL registered in the Apple Developer account. Set `PUBLIC_BASE_URL` to the externally reachable HTTPS origin so the generated callback URI matches the provider registration exactly.

Authlib handles the authorization-code exchange, OIDC state and nonce checks, and ID-token signature and issuer validation. Only verified provider e-mail addresses are accepted. The application issues its normal short-lived ProofHire bearer token after callback and transfers it through a short-lived HttpOnly cookie rather than placing it in the browser URL.

## Production deployment with PostgreSQL

Create a hosted PostgreSQL database (for example, a Supabase or Neon project) and copy its SSL-enabled connection URI. The app creates its tables on first start. Add `DATABASE_URL` to `.env`; production startup refuses to fall back to a local SQLite file. Uploaded certificate bytes are stored as PostgreSQL `BYTEA` rows, alongside their evidence references.

To move an existing local SQLite installation and its uploaded certificates, set `DATABASE_URL` to the destination and run `python -m backend.migrate_sqlite` from the project directory before deployment. The command requires an empty PostgreSQL destination and leaves the source database and upload folder untouched. Verify the migrated records before retiring the old local copy.

Copy `.env.example` to `.env`, set independent random values for `PROOFHIRE_SECRET` and `ENGINE_KEY`, set `DATABASE_URL`, the public HTTPS origin and provider credentials, then start the services:

```sh
docker compose up --build -d
```

Put a TLS reverse proxy in front of port 5000 and direct its traffic only to the web service. Do not publish port 5001. The database and uploaded certificates remain in hosted PostgreSQL when the web container restarts. The Compose configuration runs one web process because the in-process scoring queue is designed for one application instance; use a durable external queue before scaling horizontally. Configure regular PostgreSQL backups: free database tiers may pause when inactive, impose storage limits and omit managed backups.

After the first start, create the initial administrator interactively (no default admin password is shipped):

```sh
docker compose exec web python -m backend.bootstrap_admin
```

The command refuses to create another administrator once one exists. Sign in through `/#/login/admin` with the password you set.

Set `GITHUB_TOKEN` to a GitHub fine-grained token with public repository read access to reduce rate-limit interruptions. Recorded fictional repository fixtures are disabled in production. If the GitHub API is unavailable or rate-limited, the submission remains queued for retry instead of being scored as a missing repository.

## Temporary Render demo on the free tier

The [live Render demo](https://proofhire-web-lm31.onrender.com) uses one free web service plus one free PostgreSQL database. The web service starts the scoring engine on loopback beside the web app because Render's free plan doesn't support private services. The free web service sleeps after 15 minutes without traffic and may take about a minute to wake. Free PostgreSQL is limited to 1 GB, has no backups, and expires after 30 days. Use this configuration for a temporary demo only; do not store real candidate data. Move to paid compute and a paid database before relying on the service or adding real users. Free service hours, bandwidth, and build minutes are also limited; monitor the Render Billing page for usage.

## Scoring model and data limits

An earlier experimental estimator was fitted to synthetic labels generated from a hand-written rubric. Its validation metrics only measured how well it copied those labels, so runtime scoring applies the rubric directly by default. This score is reproducible and explainable, but it is not an empirically validated prediction of hiring outcomes. Building a validated predictive model requires human-labelled real projects; do not claim predictive accuracy until that dataset has been collected and independently evaluated. `python -m engine.train` requires the reviewed CSV at `engine/data/labelled_projects.csv`. Install `requirements-training.txt` to train or serve an experimental estimator. Review its cross-validation report before deployment. To serve a human-labelled model in Docker, set `INSTALL_TRAINING=1` when building, include the reviewed artifact at `engine/models/proofscore_model.joblib`, and set `ENGINE_USE_TRAINED_MODEL=1` at runtime. The runtime loader refuses synthetic training artifacts. Synthetic training remains available only through the explicit research-only `--allow-synthetic` option.

The default Docker image contains only production dependencies and uses a non-root account. For a human-labelled model, provide its reviewed artifact at `engine/models/proofscore_model.joblib` before building with `INSTALL_TRAINING=1`. Do not enable trained-model scoring with an artifact trained on synthetic labels.

Repository analysis reads metadata, languages, README, the default branch's recursive file tree and commit-count metadata through GitHub's API. It does not clone or execute repositories. A truncated GitHub file tree is marked as partial evidence; rate limits and transient upstream failures are retried. Only public repositories are supported.

## Configuration reference

`PROOFHIRE_SECRET` signs application and OAuth state. `ENGINE_KEY` authenticates web-to-engine requests. `DATABASE_URL` selects PostgreSQL and is required in production; omit it only for local SQLite development. `ENGINE_URL` configures the engine endpoint. `ENGINE_MODE=offline` is available for isolated development; production uses `live`. `ENGINE_FIXTURES` is off by default and should remain off outside isolated tests.


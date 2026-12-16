# Google Cloud Run

[Home](../README.md) · [Korean](cloud-run.kr.md)

Run the commands below from a GOSA checkout in Google Cloud Shell. The web editor gets a public HTTPS address. Firestore Native stores accounts, sessions, language preferences, style templates and project metadata. A private Cloud Storage bucket holds the full project JSON, including images. The Cloud Run container uses its local filesystem for temporary rendering files. [Cloud Run source deployments](https://docs.cloud.google.com/run/docs/deploying-source-code)

## Prepare the project

Choose a Google Cloud project with billing enabled. Use a dedicated database and bucket for GOSA. The defaults are the Seoul region, service and database named `gosa`, and bucket `PROJECT_ID-gosa-projects`. To change them, export `REGION`, `SERVICE`, `GOSA_FIRESTORE_DATABASE` or `GOSA_STORAGE_BUCKET` before setup and keep those values for subsequent deployments. Firestore, Storage, builds and image storage may incur charges even when the web service scales to zero.

With the intended project selected in Cloud Shell, save its ID once in the root of your checkout. Git ignores `.PROJECT_ID`. Each new shell can use the saved ID. To override it for a command, set `PROJECT_ID` in the environment.

```bash
gcloud config get-value project > .PROJECT_ID
export REGION=asia-northeast3
./gosa-cloudrun.sh setup
```

Run setup as an administrator who can enable APIs, provision Firestore and Storage, create service accounts and grant IAM roles. It creates the `gosa-build` and `gosa-run` identities. The builder receives `roles/run.builder`. The runtime receives `roles/datastore.user` on the selected database and `roles/storage.objectUser` on the bucket. Setup enforces uniform access and public access prevention on the selected bucket, including an existing one. It enables TTL on expired sessions and sign-in attempt records. The app checks expiry on every session lookup.

The deployer needs Cloud Run source deployment permissions, Service Usage Consumer and permission to act as both service accounts. Making the HTTPS endpoint public requires permission to change the invoker check and an organization policy that allows public access. Keep Firestore client access closed for the GOSA database. The web service accesses data using its attached runtime identity. [Source deployment roles](https://docs.cloud.google.com/run/docs/deploying-source-code) · [Public access](https://docs.cloud.google.com/run/docs/authenticating/public)

## Configure registration and deploy

For invitation-only registration, run the following command and enter an eight-character invitation code at the hidden prompt. To keep the local code, enter the value of `GOSA_INVITE_CODE` from the local installation. The command creates a Secret Manager version, grants the runtime access to that secret and prints an `export GOSA_INVITE_SECRET=...` command. Run the printed command in the same shell. Repeat this procedure to rotate the code. [Cloud Run secrets](https://docs.cloud.google.com/run/docs/configuring/services/secrets)

```bash
./gosa-cloudrun.sh invite
```

For open registration, use `export GOSA_INVITE_SECRET=''`. Set `GOSA_MAX_QUESTIONS_PER_PROJECT` and `GOSA_MAX_IMAGES_PER_PROJECT` to limit questions and images per project. Omit either variable or set it to zero to allow any count. A full `deploy` reads these settings from the shell. A `deploy --source-only` keeps the existing service settings. Local `.env`, SQLite files and generated papers are excluded from the source upload.

```bash
./gosa-cloudrun.sh deploy
./gosa-cloudrun.sh url
./gosa-cloudrun.sh check
```

The deployment enables secure cookies, allocates 1 CPU and 2 GiB per instance, and processes one request at a time per instance, with zero to two instances. The startup probe checks Firestore and bucket access through `/health`. The check command verifies that signed-out requests to the editor API return HTTP 401. To also render a sample PDF, set `GOSA_CHECK_COOKIE_FILE` to the path of a curl cookie file containing a valid GOSA session for the service URL. Sign in and save a project with an image, reopen it, and download the paper to verify the account workflow on your deployment.

## Connect a .cloud.run URL

After deployment, use the same `PROJECT_ID`, `REGION` and `SERVICE`. The default address is `gosa-exam.cloud.run`. To choose another, pass its full hostname to either of the first two commands. Use 6–63 lowercase letters, digits or hyphens before `.cloud.run`, with a letter or digit at each end. [Cloud Run custom URLs](https://docs.cloud.google.com/run/docs/custom-urls)

```bash
./gosa-cloudrun.sh domain-check gosa-exam.cloud.run
./gosa-cloudrun.sh domain gosa-exam.cloud.run
./gosa-cloudrun.sh domains
```

`domain-check` runs a dry run. `domain` repeats the check and creates the mapping if it succeeds. `domains` lists the mappings in the selected project and region. [gcloud domain mapping reference](https://docs.cloud.google.com/sdk/gcloud/reference/beta/run/domain-mappings/create)

## Updates and existing data

For an existing service, use its saved `.PROJECT_ID` or export `PROJECT_ID`. Use the same `REGION` and `SERVICE` as the initial deployment. Run the following commands from the GOSA checkout.

```bash
./gosa-cloudrun.sh update-deploy
./gosa-cloudrun.sh check
```

`update-deploy` pulls the current Git branch from its configured upstream with `--ff-only`, then builds and deploys the updated checkout. Commit or stash tracked edits first. If the pull fails, the command stops before deployment. The new revision inherits the service’s invitation setting, image limit, database and bucket. To deploy the current checkout directly, use `./gosa-cloudrun.sh deploy --source-only`.

Inspect the serving revision or logs with the following commands.

```bash
./gosa-cloudrun.sh status
./gosa-cloudrun.sh logs
```

Cloud storage starts empty on first deployment. Existing SQLite installations can continue to use Docker Compose. To bring over a draft, export **Full project** locally, import it in the cloud editor and save it to the destination account. Exported projects include images and the project stylesheet. Account credentials, sessions and the account’s separate template library are outside the project export.

Project saves upload a new object before the Firestore revision changes. Concurrent edits are checked against the saved revision. Superseded objects are deleted after publication. An interrupted request can leave an unreferenced object in the bucket. Keep Firestore and bucket backups together for recovery. Age-based deletion rules on the live project prefix can remove an active exam. [Firestore backups](https://docs.cloud.google.com/firestore/native/docs/backups) · [Cloud Storage soft delete](https://docs.cloud.google.com/storage/docs/soft-delete)

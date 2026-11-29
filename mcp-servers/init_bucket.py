"""Create the MinIO bucket if needed (run once at startup by the `minio-init` compose service)."""
import os
import sys
import time

from minio import Minio

endpoint = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
bucket = os.getenv("MINIO_BUCKET", "dataonboard")
client = Minio(
    endpoint.replace("http://", "").replace("https://", ""),
    access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
    secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
    secure=endpoint.startswith("https://"),
)
for attempt in range(30):
    try:
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
            print(f"created bucket {bucket}")
        else:
            print(f"bucket {bucket} already exists")
        sys.exit(0)
    except Exception as exc:  # MinIO not ready yet
        print(f"waiting for MinIO ({exc.__class__.__name__})", flush=True)
        time.sleep(2)
sys.exit(1)

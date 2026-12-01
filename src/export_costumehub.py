"""Xuất tương tác (khách, trang phục) từ CSDL CostumeHub ra CSV để train.

Chỉ ĐỌC CSDL. Lấy 3 loại tương tác ngầm: thuê, yêu thích, đánh giá; kèm loại / dịp / giá trang phục.
Cấu hình kết nối lấy từ file .env của dự án này (chép từ .env.example rồi điền).
- DB_DOCKER_CONTAINER có giá trị (mặc định costumehub_db): đọc qua docker exec + psql,
  vì CSDL trong Docker không mở cổng mạng. Không cần mật khẩu.
- Để trống: kết nối trực tiếp bằng DB_HOST/DB_PORT/... (Postgres ngoài Docker hoặc SQLite).

  python src/export_costumehub.py
  python src/export_costumehub.py --env duong/dan/khac/.env --out data/costumehub_interactions.csv
  python src/export_costumehub.py --url sqlite:///../CostumeHub-demo-main/CostumeHub-demo-main/data/costumehub.sqlite
"""
import argparse
import io
import os
import subprocess
from urllib.parse import quote_plus

import pandas as pd

DEFAULT_ENV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")

QUERY = """
SELECT r."UserID" AS "user", ri."ProductID" AS item, r."StartDate" AS ts, 'rent' AS kind
FROM "RentalItems" ri JOIN "Rentals" r ON r."RentalID" = ri."RentalID"
WHERE r."UserID" IS NOT NULL AND ri."ProductID" IS NOT NULL
UNION ALL
SELECT "UserID", "ProductID", "createdAt", 'favorite' FROM "Favorites"
UNION ALL
SELECT "UserID", "ProductID", "createdAt", 'review' FROM "Reviews" WHERE "isHidden" = false
"""

# sản phẩm: đặc trưng cho mô hình *_f (loại, dịp mặc, giá) + thông tin hiển thị cho web demo
ITEMS_QUERY = """
SELECT "ProductID" AS item, "ProductType" AS type, "Occasion" AS occasion, "Price" AS price,
       "ProductName" AS name, "PathImage" AS image, "SizeChart" AS size_chart, "Status" AS status
FROM "Products"
"""
IMAGE_DIRS = ["/app/public/img", "/app/public/uploads"]   # ảnh sản phẩm trong container web CostumeHub


def read_env(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def url_from_env(path):
    env = read_env(path)
    if env.get("DB_DIALECT", "postgres") == "sqlite":
        storage = env.get("SQLITE_STORAGE", "./data/costumehub.sqlite")
        return "sqlite:///" + os.path.abspath(os.path.join(os.path.dirname(path), storage)).replace("\\", "/")
    return "postgresql+psycopg2://{}:{}@{}:{}/{}".format(
        quote_plus(env.get("DB_USER", "postgres")), quote_plus(env.get("DB_PASSWORD", "")),
        env.get("DB_HOST", "localhost"), env.get("DB_PORT", "5432"), env.get("DB_NAME", "costumehub"))


def read_via_sqlalchemy(url, query):
    from sqlalchemy import create_engine, text
    engine = create_engine(url)
    if engine.dialect.name != "postgresql":
        query = query.replace("= false", "= 0")
    with engine.connect() as conn:
        return pd.read_sql(text(query), conn)


def read_via_docker(container, query):
    """CSDL CostumeHub trong Docker không mở cổng mạng (chỉ socket nội bộ),
    nên đọc bằng psql bên trong container. Chỉ chạy lệnh COPY ... TO STDOUT (đọc)."""
    sql = "COPY (" + " ".join(query.split()) + ") TO STDOUT WITH CSV HEADER"
    cmd = ["docker", "exec", container, "psql", "-U", "postgres", "-d", "costumehub",
           "-v", "ON_ERROR_STOP=1", "-c", sql]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
    except FileNotFoundError:
        raise SystemExit("Không tìm thấy lệnh docker. Mở Docker Desktop rồi chạy lại.")
    except subprocess.CalledProcessError as e:
        raise SystemExit(f"Lỗi khi đọc CSDL trong container '{container}' (web đã chạy chưa?):\n{e.stderr}")
    return pd.read_csv(io.StringIO(out.stdout))


def copy_images(container, dest):
    """Chép ảnh sản phẩm từ container web CostumeHub sang web/static/costumehub (chỉ đọc container)."""
    env = {**os.environ, "MSYS_NO_PATHCONV": "1"}       # Git Bash không đổi /app/... thành đường dẫn Windows
    os.makedirs(dest, exist_ok=True)
    for d in IMAGE_DIRS:
        out = os.path.join(dest, os.path.basename(d))
        r = subprocess.run(["docker", "cp", f"{container}:{d}/.", out], capture_output=True, text=True, env=env)
        if r.returncode:
            print(f"  (bỏ qua {d}: {r.stderr.strip()[:120]})")
    n = sum(len(f) for _, _, f in os.walk(dest))
    print(f"Đã chép {n} ảnh sản phẩm -> {dest}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--env", default=DEFAULT_ENV, help="file .env (mặc định: .env của dự án này)")
    g.add_argument("--url", help="SQLAlchemy URL, dùng thay cho .env")
    p.add_argument("--out", default="data/costumehub_interactions.csv")
    a = p.parse_args()

    if not a.url and not os.path.isfile(a.env):
        p.error(f"Không thấy {a.env}. Chép .env.example thành .env rồi điền thông tin CSDL.")
    container = "" if a.url else read_env(a.env).get("DB_DOCKER_CONTAINER", "")
    read = (lambda q: read_via_docker(container, q)) if container else         (lambda q: read_via_sqlalchemy(a.url or url_from_env(a.env), q))
    df, items = read(QUERY), read(ITEMS_QUERY)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    df.to_csv(a.out, index=False)
    items_path = os.path.join(os.path.dirname(os.path.abspath(a.out)), "costumehub_items.csv")
    items.to_csv(items_path, index=False)   # data.load_costumehub đọc file này cùng thư mục
    print(f"Đã xuất {len(df)} tương tác ({df['user'].nunique()} khách, {df['item'].nunique()} trang phục) -> {a.out}")
    print(df["kind"].value_counts().to_string())
    print(f"Đã xuất thông tin {len(items)} trang phục -> {items_path}")

    web_container = read_env(a.env).get("COSTUMEHUB_WEB_CONTAINER", "") if not a.url else ""
    if web_container:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        copy_images(web_container, os.path.join(root, "web", "static", "costumehub"))


if __name__ == "__main__":
    main()

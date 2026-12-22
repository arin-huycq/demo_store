# Chuyển Demo Store từ PostgreSQL 14 sang 18 trên Windows

| | Nguồn | Đích |
| --- | --- | --- |
| Dịch vụ Windows | `postgresql-x64-14` | `postgresql-x64-18` |
| Địa chỉ local | `127.0.0.1:5432` | `127.0.0.1:5433` |
| Database | Bạn chọn trong danh sách | Tạo mới `demo_store_18` |

**Đã thực hiện trên máy dev** — Cài [PostgreSQL 18.7 x64](https://www.enterprisedb.com/download-postgresql-binaries) từ bộ binary EDB vào `C:\Program Files\PostgreSQL\18`, biên dịch [pgvector 1.0.0](https://github.com/pgvector/pgvector/tree/v1.0.0) cho bản này và đăng ký dịch vụ tự khởi động. Dữ liệu mới ở thư mục con `data`. Đã xác nhận cả hai dịch vụ chạy và kết nối tới database mặc định `postgres` trên 5433, thấy PostgreSQL 18.7, UTF8 và extension `vector` 1.0.0 trong schema `public`. Giữ nguyên bản 14, pgAdmin, PATH và cấu hình Spring Boot.

**Bạn tự thực hiện các bước dưới đây.** Chưa sao lưu, restore, tạo DB Store, chạy SQL dự án hoặc chạy test. Đây là cách sao chép **một database dev đáng tin cậy**. Role, mật khẩu, tablespace và quyền của cả cụm cần kế hoạch riêng nếu muốn giữ nguyên như production.

## 1. Chuẩn bị và kiểm tra đúng hai cổng

Mở PowerShell mới bằng tài khoản Windows đã cài bản 18 trên máy này. Chạy các khối theo thứ tự trong **cùng cửa sổ**. Nếu gặp lỗi, dừng tại bước đó. Không cần chạy với quyền Administrator.

```powershell
$ErrorActionPreference = 'Stop'
$bin = 'C:\Program Files\PostgreSQL\18\bin'
$credFile = "$env:LOCALAPPDATA\DemoStore\PostgreSQL18\postgres.credential.xml"
$admin18 = Import-Clixml -LiteralPath $credFile
$targetDb = 'demo_store_18'
$repo = 'C:\Learn\React\thuchanh\spring-react\demo_store'
$sqlDir = "$repo\apps\api\src\main\resources\db"
if ($env:PGHOSTADDR -or $env:PGSERVICE -or $env:PGOPTIONS) {
    throw 'Kiểm tra PGHOSTADDR, PGSERVICE và PGOPTIONS trước khi chọn server local'
}
Get-Service -Name postgresql-x64-14,postgresql-x64-18
& "$bin\pg_dump.exe" --version
$sourceUser = Read-Host 'Tên user PostgreSQL 14 có quyền đọc toàn bộ DB (Enter để dùng postgres)'
if (-not $sourceUser) { $sourceUser = 'postgres' }
$server14 = @('-h','127.0.0.1','-p','5432','-U',$sourceUser,'-W')
$server18 = @('-h','127.0.0.1','-p','5433','-U','postgres','-w')

function Invoke-StorePg18([string]$Tool, [string[]]$Options) {
    $oldPassword = $env:PGPASSWORD
    try {
        $env:PGPASSWORD = $admin18.GetNetworkCredential().Password
        & "$bin\$Tool.exe" @server18 @Options
        if ($LASTEXITCODE -ne 0) { throw "$Tool thất bại trên cổng 5433" }
    } finally {
        $env:PGPASSWORD = $oldPassword
    }
}

$info = 'SELECT current_database(), inet_server_port(), version();'
Invoke-StorePg18 'psql' @('-X','-d','postgres','-c',$info)
& "$bin\psql.exe" @server14 -X -d postgres -c $info -c '\l'
if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra kết nối PostgreSQL 14' }
```

Kỳ vọng hai dịch vụ `Running`, công cụ 18.7, kết quả SQL lần lượt là 5433/18.7 và 5432/14.x. Nhập **mật khẩu cũ của bản 14** mỗi khi thấy `Password:`. Hàm trên dùng mật khẩu mới riêng cho tiến trình kết nối 5433. Windows bảo vệ [tệp thông tin đăng nhập](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/export-clixml) theo tài khoản và máy. Giữ tệp ngoài Git, không gửi cho người khác.

Muốn thêm bản 18 trong pgAdmin, chọn **Register → Server**, đặt tên mới, nhập host `127.0.0.1`, port `5433`, maintenance database `postgres`, username `postgres`. Để điền mật khẩu, có thể dùng `$admin18.GetNetworkCredential().Password | Set-Clipboard` nếu clipboard riêng tư và không đồng bộ. Dán vào ô mật khẩu rồi chạy `Set-Clipboard -Value ' '` và xóa mục đó trong lịch sử clipboard nếu đang bật. Giữ nguyên kết nối 14.

## 2. Chọn nguồn và tạo bản sao lưu

Dừng API và các tiến trình ghi vào Store trước bản dump cuối, chờ các yêu cầu AI đang chạy kết thúc. Giữ dịch vụ PostgreSQL 14 chạy. Dump là ảnh chụp nhất quán tại một thời điểm. Mọi ghi mới sau thời điểm đó sẽ không tự sang 18.

```powershell
$sourceDb = Read-Host 'Tên chính xác của database Store trên 5432'
if ($sourceDb -notmatch '^[a-zA-Z0-9_-]+$' -or $sourceDb -in 'postgres','template0','template1') {
    throw 'Chọn tên DB ứng dụng thông thường trong danh sách ở bước 1'
}
$inventory = @'
SELECT current_database(), inet_server_port(), current_setting('server_encoding'),
       datcollate, datctype FROM pg_database WHERE datname = current_database();
SELECT extname, extversion, extnamespace::regnamespace FROM pg_extension ORDER BY extname;
SELECT count(*) AS users FROM public.users;
'@
& "$bin\psql.exe" @server14 -X -v ON_ERROR_STOP=1 -d $sourceDb -c $inventory
if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra DB nguồn và quyền đọc public.users' }
```

Ghi lại số người dùng và các extension. Nếu thiếu `public.users`, xác minh đã chọn đúng Store. Nếu nguồn dùng extension ngoài bộ chuẩn, kiểm tra bản tương thích đã có trên server 18. Nếu muốn giữ thứ tự sắp xếp đặc thù, so sánh locale nguồn với locale mặc định của đích trước khi tạo DB ở bước 3.

```powershell
$backupDir = Join-Path $env:LOCALAPPDATA 'DemoStore\Backups'
$null = New-Item -ItemType Directory -Path $backupDir -Force
$dump = Join-Path $backupDir ("{0}-pg14-{1}.dump" -f $sourceDb,(Get-Date -Format 'yyyyMMdd-HHmmss'))
if (Test-Path -LiteralPath $dump) { throw 'Tên file backup đã tồn tại' }
& "$bin\pg_dump.exe" @server14 -d $sourceDb -Fc --quote-all-identifiers --file $dump
if ($LASTEXITCODE -ne 0 -or (Get-Item -LiteralPath $dump).Length -eq 0) { throw 'Dump lỗi hoặc rỗng' }
$toc = & "$bin\pg_restore.exe" --list $dump
if ($LASTEXITCODE -ne 0) { throw 'Không đọc được mục lục backup' }
$toc | Select-String 'TABLE DATA|EXTENSION' | Select-Object -First 20
Get-Item -LiteralPath $dump | Format-List FullName,Length
Get-FileHash -LiteralPath $dump -Algorithm SHA256
```

[pg_dump 18](https://www.postgresql.org/docs/18/app-pgdump.html) đọc được server 14. `-Fc` tạo archive có mục lục, `--quote-all-identifiers` giúp tránh xung đột từ khóa giữa hai phiên bản. Mục lục đọc được chỉ xác nhận phần danh mục. Cần restore và đối chiếu để xác minh dữ liệu. Bản dump chứa dữ liệu thật, hãy giữ một bản ở nơi riêng tư được mã hóa ngoài máy trước khi chuyển hẳn.

## 3. Tạo DB mới và restore trên 5433

Chỉ chạy tiếp khi nguồn đúng và dump thành công. Dùng `template0` để bắt đầu từ DB trống. Khối này dùng UTF8 và locale mặc định của cụm mới. Có thể thêm `--lc-collate` và `--lc-ctype` cùng giá trị lấy ở bước 2 nếu cần giữ locale nguồn và Windows hỗ trợ.

```powershell
& {
    Invoke-StorePg18 'createdb' @('--maintenance-db=postgres','-T','template0','-E','UTF8',$targetDb)
    Invoke-StorePg18 'pg_restore' @(
        '-d',$targetDb,'--single-transaction','--exit-on-error',
        '--no-owner','--no-privileges','--no-tablespaces',$dump
    )
}
```

Nếu DB đã có, `createdb` báo lỗi và khối trên dừng trước khi restore. Chọn tên mới cho `$targetDb` rồi chạy lại khối. Không xóa DB cũ. [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html) chạy trong một transaction. Khi gặp lỗi SQL, thay đổi trong lần restore được rollback, còn DB vừa tạo vẫn tồn tại. Xem **lỗi đầu tiên** trước khi làm tiếp.

Với cách này, `postgres` sở hữu các đối tượng được khôi phục thông thường. Quyền cấp riêng cho user cũ và cách phân bổ tablespace cũ được bỏ qua. Nếu policy hoặc hàm cần role cụ thể, hãy xem lại các role đó trước khi phục hồi. Chỉ restore bản dump bạn tin cậy vì archive có thể chứa mã SQL chạy với quyền cao.

## 4. Bật pgvector và đối chiếu dữ liệu

[pgvector cần bật riêng theo database](https://github.com/pgvector/pgvector#getting-started). Có `vector` trong `postgres` chưa đủ cho `demo_store_18`. Nếu nguồn có extension, bản dump thông thường đã bao gồm lệnh tạo. Nếu nguồn thiếu, lệnh sau sẽ bật nó cho DB mới.

```powershell
$psql18 = @('-X','-d',$targetDb,'-v','ON_ERROR_STOP=1')
Invoke-StorePg18 'psql' ($psql18 + @('-c',$info))
Invoke-StorePg18 'psql' ($psql18 + @('-c','CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;'))
Invoke-StorePg18 'psql' ($psql18 + @('-c','ANALYZE;','-c',$inventory))
Invoke-StorePg18 'psql' ($psql18 + @('-f',"$sqlDir\chat\inspect.sql"))
```

Kỳ vọng đúng DB đích, cổng 5433, `vector | 1.0.0 | public` và số dòng `users` bằng nguồn. `NOTICE ... already exists, skipping` là bình thường nếu extension đã được restore. Kiểm tra thêm số dòng các bảng quan trọng, ví dụ sau áp dụng khi cả hai DB có bảng chat.

```powershell
$counts = 'SELECT (SELECT count(*) FROM public.conversations) AS conversations, (SELECT count(*) FROM public.messages) AS messages;'
& "$bin\psql.exe" @server14 -X -d $sourceDb -c $counts
if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra bảng chat ở nguồn' }
Invoke-StorePg18 'psql' ($psql18 + @('-c',$counts))
```

Nếu `inspect.sql` báo `MISSING_TABLE`, kiểm tra bảng có tồn tại ở nguồn và trong mục lục dump trước. Restore không thể dựng lại bảng đã thiếu từ đầu. Xem [hướng dẫn schema chat](../../apps/api/docs/chat-schema.md) cho thứ tự 01, 02, BE-01 và 03. Nếu thấy `MISSING_COLUMNS`, đối chiếu kiểu cột và constraint trước khi sửa.

**Riêng lỗi ở 03-rag.sql** — Chỉ chạy khối dưới nếu đã kiểm tra schema trên DB đích, cần bổ sung RAG và embedding có 1536 chiều. File [03-rag.sql](../../apps/api/src/main/resources/db/chat/03-rag.sql) tham chiếu `public.vector(1536)` và tạo index HNSW.

```powershell
Invoke-StorePg18 'psql' ($psql18 + @('--single-transaction','-f',"$sqlDir\chat\03-rag.sql"))
Invoke-StorePg18 'psql' ($psql18 + @('-f',"$sqlDir\chat\inspect.sql"))
```

## 5. Chuyển Spring Boot khi bạn đã sẵn sàng

Trước lần khởi động đầu, kiểm tra hàng đợi nếu có bảng BE-01. Chỉ cho một bản API xử lý AI để tránh gọi lại model cho cùng tin đã sao chép.

```powershell
$queue = 'SELECT status, count(*) FROM public.ai_reply_requests GROUP BY status;'
Invoke-StorePg18 'psql' ($psql18 + @('-c',$queue))
```

Trong phiên dev, đặt `SPRING_DATASOURCE_URL` thành `jdbc:postgresql://127.0.0.1:5433/demo_store_18` (đổi tên nếu bạn đã chọn tên khác) và `APP_AI_REPLY_ENABLED=false`. Cấu hình `SPRING_DATASOURCE_USERNAME` và `SPRING_DATASOURCE_PASSWORD` cho role ứng dụng có quyền cần thiết trên bản mới. Role nguồn không tự chuyển theo dump. Tránh cấp quyền superuser cho API. [Cấu hình dev](../../apps/api/src/main/resources/application-dev.yml) và [AiReplyWorker](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java) đọc các thiết lập này khi khởi động.

Chỉ bật worker sau khi đã đối chiếu `PENDING` và `PROCESSING` với bản nguồn. Nếu cần quay lại, dừng API và khôi phục cấu hình kết nối cũ ở 5432. Nếu đã có dữ liệu ghi riêng vào 18, đối chiếu các thay đổi đó trước khi tiếp tục ghi lên 14.

## Khi gặp lỗi

| Dấu hiệu | Cách kiểm tra |
| --- | --- |
| `connection refused` | Kiểm tra `Get-Service postgresql-x64-14,postgresql-x64-18`, địa chỉ và port. Log bản mới ở `C:\Program Files\PostgreSQL\18\data\log`. |
| `password authentication failed` | Kiểm tra đúng cổng và tài khoản. Bản 14 dùng mật khẩu cũ. Bản 18 dùng credential đã lưu trên đúng tài khoản Windows. |
| `vector.control` trong đường dẫn `PostgreSQL/14` | Cửa sổ SQL vẫn đang nối bản 14. Mở Query Tool trên DB đích, chạy `SELECT current_database(), inet_server_port(), version();`. |
| `type public.vector does not exist` | Xem `SELECT extversion, extnamespace::regnamespace FROM pg_extension WHERE extname='vector';` trong chính DB đích. Xác minh schema trước khi chạy 03. |
| `role ... does not exist` hoặc `permission denied` | Xác định role được policy, hàm hoặc ứng dụng tham chiếu. Tạo role và cấp quyền phù hợp trên 18 sau khi xem lại nhu cầu. |

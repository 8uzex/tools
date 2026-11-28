# UZEX Macro

## Tính năng
- Giữ hai chế độ nhận diện game từ ToolAuto: Rùa (A/S/D) và Enzo + Long Điếu Hải.
- Nút bật/tắt macro và phím tắt F8/F9.
- Lưu profile macro theo tên (chế độ + vùng nhận diện), tải lại profile đã lưu.
- Cấu hình được lưu trong `uzex_macro_config.json` cạnh file EXE.

## Build EXE trên Windows
Cài Python 3.11, mở CMD trong thư mục chứa `uzex_macro.py`, chạy:

```bat
python -m pip install --upgrade pip
python -m pip install pyinstaller pynput mss numpy pillow
python -m PyInstaller --clean --noconfirm --onefile --windowed --name UZEX_Macro uzex_macro.py
```

EXE nằm ở `dist\UZEX_Macro.exe`.

## Build bằng GitHub Actions
1. Tạo repository và upload `uzex_macro.py` cùng thư mục `.github/workflows/build.yml`.
2. Push lên nhánh `main`, hoặc mở Actions và chạy workflow `Build UZEX Macro EXE`.
3. Tải artifact `UZEX_Macro-Windows`, giải nén để lấy EXE.

## Lưu ý
- Bản EXE dành cho Windows, không chạy trực tiếp trên Android.
- Người dùng EXE không cần cài Python.
- Lần đầu dùng mỗi chế độ, cần bấm Chọn vùng nhận diện rồi lưu profile macro.
- EXE one-file cần quyền ghi tại thư mục chứa nó để tạo file cấu hình.

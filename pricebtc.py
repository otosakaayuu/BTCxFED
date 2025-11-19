import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sys
import os # <-- Impor 'os' yang hilang

# --- !! PENTING: Cek Nama Kolom !! ---
# Saya telah memperbarui ini berdasarkan file CSV Anda:
# File Fed: 'observation_date' (untuk tanggal), 'DFEDTARU' (untuk nilai rate)
# File BTC: 'timestamp' (untuk tanggal), 'close' (untuk harga)
#
# Skrip baru di bawah ini akan membersihkan spasi ekstra secara otomatis.
FED_DATE_COL = 'observation_date'
FED_VALUE_COL = 'DFEDTARU'
BTC_DATE_COL = 'timestamp'
BTC_PRICE_COL = 'close'
# ------------------------------------------

def load_and_merge_data(fed_file, btc_file):
    """
    Memuat, membersihkan, menggabungkan, dan mem-plot data 
    dari file Fed Rate dan Bitcoin.
    """
    try:
        # --- 1. Muat Data ---
        print(f"Memuat file Fed Rate: {fed_file}...")
        df_fed = pd.read_csv(fed_file)
        
        print(f"Memuat file Bitcoin: {btc_file}...")
        df_btc = pd.read_csv(btc_file, delimiter=';')

    except FileNotFoundError as e:
        print(f"Error: File tidak ditemukan. {e}", file=sys.stderr)
        return
    except Exception as e:
        print(f"Error saat memuat file: {e}", file=sys.stderr)
        return

    # --- PERBAIKAN: Membersihkan spasi di nama kolom ---
    df_fed.columns = df_fed.columns.str.strip()
    df_btc.columns = df_btc.columns.str.strip()
    # ---------------------------------------------------

    # --- 2. Inspeksi Awal (Sangat Penting) ---
    print("\n--- Inspeksi Data Fed Rate (Head) ---")
    print(df_fed.head(3))
    print(df_fed.info())

    print("\n--- Inspeksi Data Bitcoin (Head) ---")
    print(df_btc.head(3))
    print(df_btc.info())
    print("-" * 40)

    # Cek apakah kolom yang diasumsikan ada
    if not all(col in df_fed.columns for col in [FED_DATE_COL, FED_VALUE_COL]):
        print(f"Error: Kolom '{FED_DATE_COL}' or '{FED_VALUE_COL}' tidak ada di {fed_file}", file=sys.stderr)
        print(f"Kolom yang ada: {df_fed.columns.tolist()}", file=sys.stderr)
        return

    if not all(col in df_btc.columns for col in [BTC_DATE_COL, BTC_PRICE_COL]):
        print(f"Error: Kolom '{BTC_DATE_COL}' or '{BTC_PRICE_COL}' tidak ada di {btc_file}", file=sys.stderr)
        print(f"Kolom yang ada: {df_btc.columns.tolist()}", file=sys.stderr)
        return
        
    # --- 3. Pembersihan & Transformasi ---
    print("\nMemulai pembersihan dan transformasi data...")
    
    # Konversi kolom tanggal ke datetime
    df_fed['date'] = pd.to_datetime(df_fed[FED_DATE_COL], errors='coerce')
    df_btc['date'] = pd.to_datetime(df_btc[BTC_DATE_COL], errors='coerce')

    # === PERBAIKAN UNTUK 'TypeError: Cannot join tz-naive with tz-aware' ===
    # Cek jika data BTC memiliki timezone (tz-aware)
    if pd.api.types.is_datetime64_any_dtype(df_btc['date']) and df_btc['date'].dt.tz is not None:
        print("Info: Menghapus timezone (UTC) dari data BTC agar 'tz-naive'...")
        df_btc['date'] = df_btc['date'].dt.tz_localize(None)
    # ======================================================================

    # Normalisasi tanggal (hapus info jam/menit/detik)
    df_fed['date'] = df_fed['date'].dt.normalize()
    df_btc['date'] = df_btc['date'].dt.normalize()

    # Hapus baris yang gagal di-parse tanggalnya
    df_fed = df_fed.dropna(subset=['date'])
    df_btc = df_btc.dropna(subset=['date'])

    # Mengambil kolom yang relevan
    if df_btc[BTC_PRICE_COL].dtype == 'object':
        df_btc[BTC_PRICE_COL] = df_btc[BTC_PRICE_COL].astype(str).str.replace(r'[$,]', '', regex=True)
    
    df_btc[BTC_PRICE_COL] = pd.to_numeric(df_btc[BTC_PRICE_COL], errors='coerce')
    
    df_btc_clean = df_btc[['date', BTC_PRICE_COL]].copy()
    df_fed_clean = df_fed[['date', FED_VALUE_COL]].copy()

    # Data Fed Rate mungkin punya duplikat tanggal, kita ambil yg terakhir
    df_fed_clean = df_fed_clean.drop_duplicates(subset='date', keep='last')
    
    # --- 4. Menggabungkan Data (Merge & ffill) ---
    print("Menggabungkan data...")
    
    # Atur tanggal sebagai index untuk kedua DataFrame
    df_btc_clean = df_btc_clean.set_index('date')
    df_fed_clean = df_fed_clean.set_index('date')

    # Gabungkan (join) berdasarkan index (tanggal)
    df_merged = df_btc_clean.join(df_fed_clean, how='left')

    # !! Langkah Paling Penting: Forward-Fill (ffill) !!
    df_merged[FED_VALUE_COL] = df_merged[FED_VALUE_COL].ffill()

    # Reset index agar 'date' kembali jadi kolom
    df_merged = df_merged.reset_index()

    # Hapus baris di awal yang mungkin masih NaN
    df_merged = df_merged.dropna()

    print("\n--- Data Gabungan (Head) ---")
    print(df_merged.head())
    print("\n--- Data Gabungan (Tail) ---")
    print(df_merged.tail())

    # --- 5. Simpan ke CSV ---
    # Mendefinisikan SCRIPT_DIR jika belum ada
    try:
        SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        SCRIPT_DIR = os.getcwd()
        
    output_csv = os.path.join(SCRIPT_DIR, 'btc_vs_fed_rate_merged.csv')
    df_merged.to_csv(output_csv, index=False)
    print(f"\n✅ Data gabungan telah disimpan sebagai: {output_csv}")

    # --- 6. Visualisasi (Plotly) ---
    print("Membuat visualisasi Plotly...")
    
    # Buat chart dengan 2 sumbu Y
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Sumbu Y1: Harga BTC
    fig.add_trace(
        go.Scatter(
            x=df_merged['date'], 
            y=df_merged[BTC_PRICE_COL], 
            name="Harga BTC (USD)",
            line=dict(color='orange')
        ),
        secondary_y=False,
    )

    # Sumbu Y2: Fed Rate
    fig.add_trace(
        go.Scatter(
            x=df_merged['date'], 
            y=df_merged[FED_VALUE_COL], 
            name=f"{FED_VALUE_COL} (%)",
            line=dict(color='#00FFFF', dash='dot') # Warna Cyan
        ),
        secondary_y=True,
    )

    # Mempercantik layout
    fig.update_layout(
        title_text='Harga Bitcoin vs. Suku Bunga Fed (Data Gabungan)',
        xaxis_title='Tanggal',
        plot_bgcolor='#1e1e1e',  # Latar belakang plot gelap
        paper_bgcolor='#1e1e1e', # Latar belakang kertas gelap
        font_color='white',      # Teks putih
        hovermode='x unified',
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        )
    )

    # Mengatur judul Sumbu Y
    fig.update_yaxes(
        title_text="<b>Harga BTC (USD)</b> - Skala Log", 
        type="log",  # Skala logaritmik cocok untuk harga BTC
        secondary_y=False, 
        color='orange'
    )
    fig.update_yaxes(
        title_text=f"<b>{FED_VALUE_COL} (%)</b>", 
        type="linear", 
        secondary_y=True, 
        color='#00FFFF'
    )

    # Menyimpan sebagai file HTML
    output_html = os.path.join(SCRIPT_DIR, 'btc_vs_fed_rate_chart.html')
    fig.write_html(output_html)
    print(f"✅ Chart interaktif telah disimpan sebagai: {output_html}")
    
    # Tampilkan chart di browser
    print("Menampilkan chart...")
    fig.show()


# --- Panggil Fungsi Utama ---
# Dapatkan path direktori skrip saat ini
try:
    CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    CURRENT_DIR = os.getcwd()

# Definisikan path file input
FED_FILE = os.path.join(CURRENT_DIR, 'DFEDTARU.csv')
BTC_FILE = os.path.join(CURRENT_DIR, 'Bitcoin_9_16_2025-11_17_2025_historical_data_coinmarketcap.csv')

load_and_merge_data(
    fed_file=FED_FILE, 
    btc_file=BTC_FILE
)
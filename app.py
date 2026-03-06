import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import glob
import os
import numpy as np

st.set_page_config(page_title="生産計画負荷可視化", layout="wide")

st.title("📊 生産計画負荷可視化アプリ")

# --- ファイル一覧の取得 ---
csv_files = sorted(glob.glob("ProductionPlan_*.csv"), reverse=True)
if not csv_files:
    st.error("生産計画のCSVファイル(ProductionPlan_*.csv)が見つかりません。")
    st.stop()

# --- サイドバー：ファイル選択 ---
st.sidebar.header("📁 データソース")
selected_csv_file = st.sidebar.selectbox(
    "読み込むCSVを選択",
    options=csv_files,
    index=0,
    format_func=lambda x: os.path.basename(x)
)

# --- データ読み込み ---
@st.cache_data
def load_data(csv_file):
    master_file = "基準工数マスタ.xlsx"
    cap_master_file = "生産能力マスタ.xlsx"
    
    # CSV読み込み
    df = pd.read_csv(csv_file, encoding='cp932')
    
    # 完了状態の除外
    df = df[~df['計画状態'].str.contains('完了', na=False)]
    
    # 工数マスタ読み込み
    df_master = pd.read_excel(master_file)
    df_master = df_master.rename(columns={'行ラベル': '出荷品番', '合計 / 工数': '基準工数'})
    
    # 能力マスタ読み込み
    df_cap_master = None
    if os.path.exists(cap_master_file):
        try:
            df_cap_master = pd.read_excel(cap_master_file)
            # カラム名を標準化
            df_cap_master.columns = ['取引先', '能力']
        except Exception as e:
            st.warning(f"能力マスタの読み込みに失敗しました(デフォルト値を使用します): {e}")

    # 型を揃える
    df['出荷品番'] = df['出荷品番'].astype(str)
    df_master['出荷品番'] = df_master['出荷品番'].astype(str)
    
    # 結合
    df = pd.merge(df, df_master, on='出荷品番', how='left')
    df['基準工数'] = df['基準工数'].fillna(0)
    
    # 負荷計算
    df['負荷'] = df['出荷数'] * df['基準工数']
    
    # 日付変換
    df['出荷日'] = pd.to_datetime(df['出荷日'])
    
    # --- 期間フィルタリング (当日〜20日先) ---
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    end_date = today + timedelta(days=20)
    
    # 基本の20日フィルタ
    df = df[(df['出荷日'] >= today) & (df['出荷日'] <= end_date)]
    
    # 土日を除外 (USER要望: 判定期間と期間能力計算時に土日を除外)
    df = df[df['出荷日'].dt.dayofweek < 5]
    
    # 稼働日（平日）のリストを作成
    all_days = pd.date_range(start=today, end=end_date)
    working_days = all_days[all_days.dayofweek < 5].tolist()
    
    return df, today, end_date, df_cap_master, working_days

try:
    df_raw, filter_start, filter_end, df_cap_master, working_days = load_data(selected_csv_file)
except Exception as e:
    st.error(f"データの読み込みに失敗しました: {e}")
    st.stop()

st.info(f"📅 判定期間（稼働日のみ）: {filter_start.strftime('%Y-%m-%d')} 〜 {filter_end.strftime('%Y-%m-%d')} (期間内の土日は除外されます)")

# --- サイドバー設定 ---
st.sidebar.header("⚙️ 設定")

# 粒度選択 (1日から21日まで選択可能)
granularity = st.sidebar.selectbox(
    "判定期間（稼働日数）",
    options=list(range(1, 22)),
    index=20,
    help="指定した稼働日数分の負荷を合計し、期間合計能力と比較します。土日は含まれません。"
)

# 取引先リスト
customers = sorted(df_raw['取引先'].unique().tolist())

with st.sidebar.expander("🏢 1日あたりの生産能力設定"):
    st.info("各取引先の1日あたりの能力を入力してください。マスタから自動読み込みされています。")
    capacities = {}
    
    # 読み込んだ能力マスタを辞書化 (取引先 -> 能力)
    cap_dict = {}
    if df_cap_master is not None:
        cap_dict = dict(zip(df_cap_master['取引先'], df_cap_master['能力']))

    for customer in customers:
        # マスタに値があればそれを使用、なければ1000.0をデフォルトに
        default_val = float(cap_dict.get(customer, 1000.0))
        
        capacities[customer] = st.number_input(
            f"{customer}",
            min_value=0.0,
            value=default_val,
            step=10.0,
            key=f"cap_{customer}"
        )

# --- データ処理（集計） ---
df_processed = df_raw.copy()

# 粒度に応じた日付の丸めと範囲判定
# 今日から数えて n稼働日目までの日付を特定
if len(working_days) >= granularity:
    target_end_date = working_days[granularity - 1]
else:
    target_end_date = working_days[-1]

# 判定範囲内かどうかのフラグ
df_processed['is_in_range'] = df_processed['出荷日'] <= target_end_date

# 集計 (n稼働日単位での合計負荷)
df_range_summary = df_processed[df_processed['is_in_range']].groupby('取引先')['負荷'].sum().reset_index()

# 表示用の集計
df_daily_agg = df_processed.groupby(['出荷日', '取引先'])['負荷'].sum().reset_index().rename(columns={'出荷日': '集計日'})

# 集計単位あたりの能力に変換
# USER要望: granularity=1のときは 1日能力*1、granularity=2のときは 1日能力*1、granularity=3のときは 1日能力*2
if granularity == 1:
    multiplier = 1
else:
    multiplier = granularity - 1

agg_capacities = {c: v * multiplier for c, v in capacities.items()}

# --- 可視化 ---
st.subheader(f"📈 負荷状況分析 ({granularity}稼働日間合計)")

# 表示する取引先を選択
selected_customers = st.multiselect(
    "分析対象の取引先を選択",
    options=customers,
    default=customers
)

if not selected_customers:
    st.warning("取引先を選択してください。")
else:
    # グラフ表示
    fig = go.Figure()
    
    for customer in selected_customers:
        # 指定されたn日間の合計を1つ表示するのではなく、
        # 「そのn日間がどのような負荷になっているか」を視覚化するため
        # 従来の日次に近い表示（ただしスケール合わせ）を行う
        cust_daily = df_daily_agg[
            (df_daily_agg['取引先'] == customer) & 
            (df_daily_agg['集計日'] < filter_start + timedelta(days=granularity))
        ]
        
        cap_val = agg_capacities[customer]
        total_load = cust_daily['負荷'].sum()
        
        # 棒グラフ (n日間の合計を表示)
        fig.add_trace(go.Bar(
            x=[f"本日〜{granularity}日後"],
            y=[total_load],
            name=f"{customer}",
            hovertemplate=f"<b>{customer}</b><br>期間合計負荷: %{{y:.1f}}<br>期間合計能力: {cap_val:.1f}<br>判定負荷率: %{{customdata:.1f}}%<extra></extra>",
            customdata=[(total_load / cap_val * 100).round(1)] if cap_val > 0 else [0]
        ))
        
        # 能力ライン (n日分の能力)
        fig.add_trace(go.Scatter(
            x=[f"本日〜{granularity}日後"],
            y=[cap_val],
            mode='markers',
            marker=dict(symbol='line-ew-open', size=40, line=dict(width=3, color='white')),
            name=f"{customer} 能力上限",
            showlegend=False
        ))

    fig.update_layout(
        barmode='group',
        xaxis_title=f"判定区間 ({granularity}日間)",
        yaxis_title="工数合計",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=450,
        template="plotly_dark"
    )
    st.plotly_chart(fig, use_container_width=True)

# --- 統計 / 負荷率チェック ---
st.divider()
st.subheader(f"📋 負荷状況サマリー ({filter_start.strftime('%m/%d')} を起点とした {granularity} 稼働日間)")

# 表示用ラベルの作成
if granularity == 1:
    cap_label = "1稼働日合計能力"
else:
    cap_label = f"{granularity-1}稼働日合計能力"

date_limit_str = target_end_date.strftime('%m/%d')
load_label = f"{date_limit_str}までの合計負荷"

if selected_customers:
    summary_data = []
    for customer in selected_customers:
        # n日間の合計負荷を計算
        load_sum = df_range_summary[df_range_summary['取引先'] == customer]['負荷'].sum()
        cap_total = agg_capacities[customer]
        
        rate = (load_sum / cap_total * 100).round(1) if cap_total > 0 else 0.0
        status = "🔴 超過" if rate > 100 else ("🟡 警戒(90%+)" if rate > 90 else "✅ 正常")
            
        summary_data.append({
            "取引先": customer,
            "1日能力": capacities[customer],
            cap_label: round(cap_total, 1),
            load_label: round(load_sum, 1),
            "負荷率(%)": rate,
            "判定": status
        })
    
    df_summary = pd.DataFrame(summary_data)
    
    # --- 全体合算行の追加 ---
    if not df_summary.empty:
        total_cap_1d = round(df_summary['1日能力'].sum(), 1)
        total_cap_nd = round(df_summary[cap_label].sum(), 1)
        total_load_nd = round(df_summary[load_label].sum(), 1)
        total_rate = (total_load_nd / total_cap_nd * 100).round(1) if total_cap_nd > 0 else 0.0
        total_status = "🔴 超過" if total_rate > 100 else ("🟡 警戒(90%+)" if total_rate > 90 else "✅ 正常")
        
        # 新しい行を作成（辞書形式）
        total_row = pd.DataFrame([{
            "取引先": "■ 全体合計 (合算)",
            "1日能力": total_cap_1d,
            cap_label: total_cap_nd,
            load_label: total_load_nd,
            "負荷率(%)": total_rate,
            "判定": total_status
        }])
        
        # concatを使用して追加
        df_summary = pd.concat([df_summary, total_row], ignore_index=True)

    st.table(df_summary)

    # 期間全体の推移確認
    with st.expander("📄 期間内（当日〜20日先）の全データを日次で確認"):
        st.dataframe(df_daily_agg[df_daily_agg['取引先'].isin(selected_customers)], hide_index=True)

# --- 基準工数未登録機種のチェック ---
st.divider()
st.subheader("⚠️ 基準工数マスタ 未登録チェック")

# 基準工数がNaNまたは0のデータを抽出（選択された取引先に限定せず、全データから抽出）
df_missing_master = df_raw[
    (df_raw['基準工数'].isna()) | (df_raw['基準工数'] == 0)
].copy()

if not df_missing_master.empty:
    # 表示用に整理
    df_missing_display = df_missing_master[['出荷品番', '出荷日', '取引先', '出荷数']].drop_duplicates()
    
    st.warning(f"基準工数マスタに登録されていない、または工数が0の機種が {len(df_missing_display)} 件見つかりました。")
    
    with st.expander("📝 未登録機種リストを確認・ダウンロード"):
        st.dataframe(df_missing_display, hide_index=True)
        
        # CSVダウンロード用変換
        csv_data = df_missing_display.to_csv(index=False).encode('cp932')
        
        st.download_button(
            label="📩 未登録機種リストをCSVでダウンロード",
            data=csv_data,
            file_name=f"missing_labor_time_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv",
        )
else:
    st.success("✅ すべての機種の基準工数が登録されています。")

# --- 【新機能】出荷スケジュール詳細（品番別・日次マトリクス） ---
st.divider()
st.subheader("📅 出荷スケジュール詳細 (品番別・日次)")

if selected_customers:
    col1, col2 = st.columns(2)
    with col1:
        display_mode = st.radio(
            "表示モード",
            options=["取引先別に表示 (個別)", "全取引先を一覧表示 (一括)"],
            horizontal=True,
            key="matrix_display_mode"
        )
    with col2:
        display_metric = st.radio(
            "表示項目",
            options=["出荷数", "生産時間", "両方表示"],
            horizontal=True,
            key="matrix_display_metric",
            help="生産時間は（出荷数 × 基準工数）で計算されます。"
        )
    
    # 指標の決定
    if display_metric == "出荷数":
        val_cols = ['出荷数']
        rename_map = {'出荷数': '数'}
    elif display_metric == "生産時間":
        val_cols = ['負荷']
        rename_map = {'負荷': '時間'}
    else:
        val_cols = ['出荷数', '負荷']
        rename_map = {'出荷数': '数', '負荷': '時間'}

    # 選択された取引先のデータのみを対象
    df_matrix_base = df_raw[df_raw['取引先'].isin(selected_customers)].copy()
    
    if not df_matrix_base.empty:
        if display_mode == "全取引先を一覧表示 (一括)":
            # --- 一括表示モード ---
            with st.container():
                # ピボットテーブルの作成
                pivot_all = df_matrix_base.pivot_table(
                    index=['取引先', '出荷品番'],
                    columns='出荷日',
                    values=val_cols,
                    aggfunc='sum',
                    fill_value=0
                )
                
                # 名称変更と整形
                if display_metric == "両方表示":
                    # MultiIndexの名称変更
                    pivot_all = pivot_all.rename(columns=rename_map, level=0)
                    # カラムの順序を「日付」優先に変更（日付の下に数・時間）
                    pivot_all = pivot_all.reorder_levels([1, 0], axis=1).sort_index(axis=1)
                    pivot_all.columns = [f"{d.strftime('%m/%d')} {m}" for d, m in pivot_all.columns]
                else:
                    # 指標が一つの場合でもMultiIndexになるため、レベルを下げる
                    pivot_all.columns = pivot_all.columns.get_level_values(1)
                    pivot_all.columns = [col.strftime('%m/%d') for col in pivot_all.columns]
                
                # 指標が生産時間を含む場合は丸め処理
                if "負荷" in val_cols:
                    pivot_all = pivot_all.round(1)
                
                # 行ごとの合計計算
                row_totals = pivot_all.sum(axis=1).round(1)
                
                # 列ごとの合計（総合計行）の作成
                col_totals = pivot_all.sum(axis=0).round(1)
                
                # 0を空欄に置換
                pivot_all = pivot_all.replace(0, "")
                
                # 合計列を追加
                pivot_all['合計'] = row_totals
                
                # 取引先・品番順にソート (総合計を入れる前に行う)
                pivot_all = pivot_all.sort_index()
                
                # 総合計行をデータフレームとして作成
                total_row = pd.DataFrame([col_totals], index=[('■ 総合計', '---')])
                total_row['合計'] = col_totals.sum().round(1)
                total_row.columns = pivot_all.columns # カラム名を合わせる
                
                # 総合計を最後に結合 (最下部に表示)
                pivot_all = pd.concat([pivot_all, total_row])
                
                st.dataframe(pivot_all, use_container_width=True)
        else:
            # --- 個別表示モード ---
            st.info("取引先ごとのパネルをクリックすると詳細が表示されます。")
            for customer in selected_customers:
                df_cust = df_matrix_base[df_matrix_base['取引先'] == customer]
                if df_cust.empty:
                    continue
                    
                with st.expander(f"🏢 {customer} の出荷スケジュール"):
                    pivot_df = df_cust.pivot_table(
                        index='出荷品番',
                        columns='出荷日',
                        values=val_cols,
                        aggfunc='sum',
                        fill_value=0
                    )
                    
                    if display_metric == "両方表示":
                        pivot_df = pivot_df.rename(columns=rename_map, level=0)
                        pivot_df = pivot_df.reorder_levels([1, 0], axis=1).sort_index(axis=1)
                        pivot_df.columns = [f"{d.strftime('%m/%d')} {m}" for d, m in pivot_df.columns]
                    else:
                        # 指標が一つの場合でもMultiIndexになるため、レベルを下げる
                        pivot_df.columns = pivot_df.columns.get_level_values(1)
                        pivot_df.columns = [col.strftime('%m/%d') for col in pivot_df.columns]
                    
                    if "負荷" in val_cols:
                        pivot_df = pivot_df.round(1)
                    
                    # 行ごとの合計
                    row_totals = pivot_df.sum(axis=1).round(1)
                    
                    # 列ごとの合計（総合計行）
                    col_totals = pivot_df.sum(axis=0).round(1)
                    
                    # 0を置換
                    pivot_df = pivot_df.replace(0, "")
                    
                    # 合計列を追加
                    pivot_df['合計'] = row_totals
                    
                    # 品番順にソート
                    pivot_df = pivot_df.sort_index()
                    
                    # 総合計行をデータフレームとして作成
                    total_row = pd.DataFrame([col_totals], index=['■ 総合計'])
                    total_row['合計'] = col_totals.sum().round(1)
                    total_row.columns = pivot_df.columns # カラム名を合わせる
                    
                    # 総合計を最後に結合
                    pivot_df = pd.concat([pivot_df, total_row])
                    
                    st.dataframe(pivot_df, use_container_width=True)
    else:
        st.write("対象の出荷データがありません。")
else:
    st.warning("取引先を選択してください。")

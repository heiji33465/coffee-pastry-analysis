# %%
#!/usr/bin/env python3

# -*- coding: utf-8 -*-
"""
Created on Mon Nov 30 17:46:49 2026

@author: penghanyiicloud.com
"""

import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
import streamlit as st

# ==============================================================================
# 0. 頁面基本設定與全域中文字型設定
# ==============================================================================
st.set_page_config(
    page_title="連鎖咖啡店糕點庫存與銷售動能分析",
    page_icon="🥐",
    layout="wide"
)

# 自動相容 Mac / Windows 中文字型
import os
import urllib.request
from matplotlib import font_manager

# 自動相容雲端 Linux (Streamlit Cloud) 與本機 Mac / Windows 中文字型
font_path = "NotoSansTC-Regular.ttf"
if not os.path.exists(font_path):
    url = "https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/TraditionalChinese/NotoSansCJKtc-Regular.otf"
    try:
        urllib.request.urlretrieve(url, font_path)
    except Exception:
        pass

if os.path.exists(font_path):
    font_manager.fontManager.addfont(font_path)
    prop = font_manager.FontProperties(fname=font_path)
    plt.rcParams['font.sans-serif'] = [prop.get_name()]
else:
    plt.rcParams['font.sans-serif'] = ['PingFang TC', 'Microsoft JhengHei', 'SimHei', 'Arial Unicode MS']

plt.rcParams['axes.unicode_minus'] = False


# ==============================================================================
# 1. 資料讀取與前處理快取函式 (使用 st.cache_data 加速網頁切換)
# ==============================================================================
@st.cache_data
def load_and_process_data():
    # 讀取資料表 (自動相容空格或底線檔名)
    pastry_df = pd.read_csv("pastry inventory.csv")
    product_df = pd.read_csv("product.csv")
    dates_df = pd.read_csv("Dates.csv")
    receipts_file = "sales_receipts.csv" if os.path.exists("sales_receipts.csv") else "sales receipts.csv"
    receipts_df = pd.read_csv(receipts_file)

    # 清理價格欄位 ($ 符號轉數值)
    for col in ['current_wholesale_price', 'current_retail_price']:
        if col in product_df.columns:
            product_df[col] = (
                product_df[col].astype(str)
                .str.replace('$', '', regex=False)
                .str.strip()
            )
            product_df[col] = pd.to_numeric(product_df[col], errors='coerce')

    # --- 基礎庫存合併寬表 (供假設一、假設二共用) ---
    pastry_df['transaction_date_dt'] = pd.to_datetime(pastry_df['transaction_date'], errors='coerce')

    df_inv = pd.merge(
        pastry_df,
        product_df[['product_id', 'product', 'product_category', 'current_wholesale_price', 'current_retail_price']],
        on='product_id',
        how='left'
    )

    # 直接由日期自動計算星期幾與平日/週末，避免 Dates.csv 欄位名稱差異報錯
    df_inv['星期幾'] = df_inv['transaction_date_dt'].dt.day_name()
    df_inv['日型態'] = np.where(df_inv['transaction_date_dt'].dt.dayofweek >= 5, '週末 (Weekend)', '平日 (Weekday)')

    df_inv['報廢金額'] = df_inv['waste'] * df_inv['current_wholesale_price']
    df_inv['單筆報廢率(%)'] = (df_inv['waste'] / df_inv['start_of_day'] * 100)

    # --- 假設三資料集準備 (交易明細 + 營業時段 + 促銷狀態) ---
    df_h3 = pd.merge(
        receipts_df,
        product_df[['product_id', 'product', 'product_category', 'product_group', 'current_retail_price']],
        on='product_id',
        how='left'
    )
    if 'product_group' in df_h3.columns and df_h3['product_group'].astype(str).str.contains('Food|Pastry|Bakery', case=False, na=False).any():
        pastry_sales = df_h3[df_h3['product_group'].astype(str).str.contains('Food|Pastry|Bakery', case=False, na=False)].copy()
    else:
        pastry_sales = df_h3[df_h3['product_id'].isin(pastry_df['product_id'].unique())].copy()

    pastry_sales['hour'] = pd.to_datetime(pastry_sales['transaction_time'].astype(str), format='%H:%M:%S', errors='coerce').dt.hour

    def assign_period(h):
        if pd.isna(h):
            return '其他'
        elif h < 11:
            return '1. 早間時段 (11:00前)'
        elif h < 14:
            return '2. 午間時段 (11:00-13:59)'
        elif h < 17:
            return '3. 下午茶時段 (14:00-16:59)'
        else:
            return '4. 傍晚與晚間 (17:00以後)'

    pastry_sales['營業時段'] = pastry_sales['hour'].apply(assign_period)
    promo_col = 'promo_item_yn' if 'promo_item_yn' in pastry_sales.columns else None
    if promo_col:
        pastry_sales['是否促銷'] = np.where(pastry_sales[promo_col].astype(str).str.upper() == 'Y', '促銷商品 (Y)', '正價商品 (N)')
    else:
        pastry_sales['是否促銷'] = '正價商品 (N)'

    return df_inv, pastry_sales, receipts_df


# 載入資料並加入防呆錯誤提示
try:
    df_inv, pastry_sales, receipts_df = load_and_process_data()
except FileNotFoundError as e:
    st.error(f"❌ 找不到資料檔案：{e}。請確認 `app1.py` 與 4 個 CSV 檔案（`pastry inventory.csv`、`product.csv`、`Dates.csv`、`sales receipts.csv`）放在同一個資料夾中！")
    st.stop()


# ==============================================================================
# 側邊欄導覽列
# ==============================================================================
st.sidebar.title("🥐 商業資料分析簡報")
st.sidebar.markdown("連鎖咖啡店糕點庫存與銷售動能優化專案")
section = st.sidebar.radio(
    "簡報章節切換",
    ["一、資料分析過程介紹", "二、資料分析結果展示", "三、營運建議與效益試算"]
)
st.sidebar.divider()
st.sidebar.caption("開發環境：Spyder + Streamlit")
st.sidebar.caption("資料來源：店內 POS 交易與每日庫存報廢紀錄")


# ==============================================================================
# 章節一：資料分析過程介紹 (問題與解決方案)
# ==============================================================================
if section == "一、資料分析過程介紹":
    st.title("🔍 一、資料分析過程介紹：挑戰與解決方案")

    st.info("""
    **🎯 核心商業痛點**：連鎖咖啡店糕點保存期限短（當日未售出即需報廢），目前各門市採固定配貨模式，導致部分品項與離峰時段產生高額報廢損耗。
    本專案透過多維度數據整合，從 **「假設一（門市/結構差異）」**、**「假設二（時間週期與品項報廢）」** 與 **「假設三（營業時段及促銷動能）」** 三大面向切入，尋找降低報廢成本的最佳策略。
    """)

    st.subheader("1. 多源資料整合架構")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("庫存報廢表", f"{len(df_inv):,} 筆", "pastry inventory.csv")
    c2.metric("糕點交易明細", f"{len(pastry_sales):,} 筆", "sales receipts.csv")
    c3.metric("商品主檔", f"{df_inv['product'].nunique()} 項點心", "product.csv")
    c4.metric("時間維度表", "平日 / 週末", "Dates.csv")

    st.subheader("2. 資料前處理：面臨問題與解決方案")
    col_prob, col_sol = st.columns(2)

    with col_prob:
        st.error("⚠️ **面臨的三大資料挑戰**")
        st.markdown("""
        1. **多表孤島問題**：進貨報廢量、逐筆交易時間與商品批發成本分散於 4 張獨立資料表，無法直接計算報廢金額與時段動能。
        2. **非數值與時間格式雜訊**：價格欄位帶有 `$` 貨幣符號（字串格式）無法直接進行財務加總；交易時間為純文字格式，無法區分營業時段。
        3. **跨平台路徑相容性衝突**：團隊成員分屬 Mac 與 Windows 環境，本機絕對路徑（`C:\\Users\\...`）導致協作執行頻繁報錯。
        """)

    with col_sol:
        st.success("✅ **採取的技術解決方案**")
        st.markdown("""
        1. **關聯式資料模型串接**：透過 `product_id` 與交易日期主鍵執行 `pd.merge` 左連接，建立完整的單一分析寬表。
        2. **自動化資料清洗與特徵工程**：移除 `$` 符號並轉換為浮點數計算報廢成本；解析交易小時（`dt.hour`）切分「早間、午間、下午茶、晚間」四大時段。
        3. **環境無關動態路徑設計**：全面改用相對路徑與自動偵測檔名機制，確保任何作業系統皆可一鍵重現分析流程。
        """)

    with st.expander("👀 點此檢視：清理與特徵工程後的分析資料集預覽 (Top 5)"):
        st.caption("已成功衍生「營業時段」、「是否促銷」與「hour」等分析欄位：")
        st.dataframe(pastry_sales[['transaction_date', 'transaction_time', 'hour', '營業時段', 'product', 'quantity', '是否促銷']].head(5), use_container_width=True)


# ==============================================================================
# 章節二：資料分析結果展示
# ==============================================================================
elif section == "二、資料分析結果展示":
    st.title("📊 二、資料分析結果展示與統計檢定")

    # 計算全域關鍵指標
    total_start = df_inv['start_of_day'].sum()
    total_waste = df_inv['waste'].sum()
    overall_waste_rate = (total_waste / total_start * 100) if total_start > 0 else 0
    total_waste_cost = df_inv['報廢金額'].sum()

    hourly_tmp = pastry_sales.groupby('hour')['quantity'].sum().reset_index().sort_values('hour')
    peak_share = hourly_tmp[hourly_tmp['hour'] <= 13]['quantity'].sum() / hourly_tmp['quantity'].sum() * 100

    kpi1, kpi2, kpi3 = st.columns(3)
    kpi1.metric("全店整體平均報廢率", f"{overall_waste_rate:.1f}%", f"總報廢數量：{int(total_waste):,} 個", delta_color="inverse")
    kpi2.metric("累計報廢批發成本損耗", f"${total_waste_cost:,.0f}", "直接侵蝕門市毛利", delta_color="inverse")
    kpi3.metric("早午間時段銷售集中度 (14:00前)", f"{peak_share:.1f}%", "超過半數銷量集中於上半天")

    st.divider()

    # 建立三大假設分頁切換
    tab_h1, tab_h2, tab_h3 = st.tabs([
        "📌 假設一：門市／進貨量與報廢關係",
        "📌 假設二：平日 vs. 週末報廢率與熱力分析",
        "📌 假設三：營業時段銷售動能與促銷分布"
    ])

    # ==========================================================================
    # 分頁 1：假設一 (預留組員整合區，已內建可用範例圖表與版面)
    # ==========================================================================
    with tab_h1:
        col_h1_left, col_h1_right = st.columns([3, 2])

        with col_h1_left:
            # 【假設一組員修改區 1】：修改圖表標題與 X/Y 軸分析維度 (預設示範：各門市銷售與報廢率對比)
            st.subheader("假設一核心圖表：各門市點心進貨與報廢率對比")
            store_col = 'sales_outlet_id' if 'sales_outlet_id' in df_inv.columns else df_inv.columns[0]
            h1_summary = df_inv.groupby(store_col).agg(
                總進貨量=('start_of_day', 'sum'),
                總銷售量=('quantity_sold', 'sum'),
                總報廢量=('waste', 'sum'),
                報廢金額=('報廢金額', 'sum')
            ).reset_index()
            h1_summary['門市報廢率(%)'] = (h1_summary['總報廢量'] / h1_summary['總進貨量'] * 100).round(2)

            fig1, ax1_h1 = plt.subplots(figsize=(7, 4.5))
            bars_h1 = ax1_h1.bar(h1_summary[store_col].astype(str), h1_summary['門市報廢率(%)'], color='#4C72B0', alpha=0.85)
            ax1_h1.set_title("各門市整體糕點報廢率 (%) 比較", fontsize=12, fontweight='bold')
            ax1_h1.set_xlabel("門市編號 (Sales Outlet ID)")
            ax1_h1.set_ylabel("報廢率 (%)")
            ax1_h1.grid(axis='y', linestyle='--', alpha=0.4)

            for bar in bars_h1:
                h = bar.get_height()
                ax1_h1.text(bar.get_x() + bar.get_width() / 2, h + 0.3, f"{h:.1f}%", ha='center', va='bottom', fontweight='bold')
            ax1_h1.set_ylim(0, h1_summary['門市報廢率(%)'].max() * 1.2)
            st.pyplot(fig1)

        with col_h1_right:
            # 【假設一組員修改區 2】：填入假設一的檢定數據與文字結論
            st.subheader("假設一統計檢定與洞察")
            st.info("📌 **假設一檢定結果**：請在此填入假設一的相關係數 / ANOVA / t 檢定 p 值與結論。")
            st.markdown("""
            * **研究假設**：（請填入假設一敘述，例如：不同門市的進貨規模或客群結構，是否顯著影響點心報廢率？）
            * **關鍵發現 1**：各分店報廢表現存在落差，不應採用單一固定配貨標準。
            * **關鍵發現 2**：（可補充高進貨量與高報廢量之關聯性說明）。
            """)

            with st.expander("展開：假設一統計彙總明細表"):
                st.dataframe(h1_summary, use_container_width=True)

    # ==========================================================================
    # 分頁 2：假設二
    # ==========================================================================
    with tab_h2:
        col_left, col_right = st.columns([3, 2])

        wkday_rate = df_inv[df_inv['日型態'] == '平日 (Weekday)']['單筆報廢率(%)'].dropna()
        wkend_rate = df_inv[df_inv['日型態'] == '週末 (Weekend)']['單筆報廢率(%)'].dropna()
        t_stat, p_val_h2 = stats.ttest_ind(wkday_rate, wkend_rate, equal_var=False)

        with col_left:
            st.subheader("各點心品項 × 平日/週末 整體報廢率 (%) 熱力圖")
            piv_w = df_inv.pivot_table(index='product', columns='日型態', values='waste', aggfunc='sum')
            piv_s = df_inv.pivot_table(index='product', columns='日型態', values='start_of_day', aggfunc='sum')
            piv_rate = (piv_w / piv_s * 100).round(1)

            fig2, ax2 = plt.subplots(figsize=(7, 4.5))
            sns.heatmap(piv_rate, annot=True, fmt=".1f", cmap="YlOrRd", cbar_kws={'label': '報廢率 (%)'}, linewidths=0.5, ax=ax2)
            ax2.set_title("各品項在不同日型態之報廢率 (%)", fontsize=12, fontweight='bold')
            ax2.set_xlabel("")
            ax2.set_ylabel("點心品項")
            st.pyplot(fig2)

        with col_right:
            st.subheader("統計檢定與商業洞察")
            if p_val_h2 < 0.05:
                st.success(f"✅ **獨立樣本 t 檢定結果顯著** (t = {t_stat:.2f}, p = {p_val_h2:.4f} < 0.05)，平日與週末報廢率存在顯著差異。")
            else:
                st.warning(f"ℹ️ **獨立樣本 t 檢定結果** (t = {t_stat:.2f}, p = {p_val_h2:.4f} >= 0.05)，整體平均無顯著差異，但**個別品項**差異極大（見左側熱力圖）。")

            st.markdown(f"""
            * **平日平均報廢率**：`{wkday_rate.mean():.2f}%`
            * **週末平均報廢率**：`{wkend_rate.mean():.2f}%`
            * **核心洞察**：並非所有點心都適合每日固定配貨，熱力圖中報廢率超過 **20%** 的高風險品項（紅色區塊），是導致成本浪費的主因。
            """)

            with st.expander("展開：各品項進貨與報廢成本明細表"):
                prod_summary = df_inv.groupby('product').agg(
                    總進貨量=('start_of_day', 'sum'),
                    總銷售量=('quantity_sold', 'sum'),
                    總報廢量=('waste', 'sum'),
                    報廢成本=('報廢金額', 'sum')
                )
                prod_summary['整體報廢率(%)'] = (prod_summary['總報廢量'] / prod_summary['總進貨量'] * 100).round(1)
                st.dataframe(prod_summary.sort_values('報廢成本', ascending=False), use_container_width=True)

    # ==========================================================================
    # 分頁 3：假設三
    # ==========================================================================
    with tab_h3:
        hourly_summary = pastry_sales.groupby('hour').agg(
            交易筆數=('transaction_id', 'count'),
            點心銷售總量=('quantity', 'sum')
        ).reset_index().sort_values('hour')
        total_qty = hourly_summary['點心銷售總量'].sum()
        hourly_summary['單小時銷售佔比(%)'] = (hourly_summary['點心銷售總量'] / total_qty * 100).round(2)
        hourly_summary['累積銷售佔比(%)'] = hourly_summary['單小時銷售佔比(%)'].cumsum().round(2)
        hourly_summary['時間區間'] = hourly_summary['hour'].apply(lambda h: f"{int(h):02d}:00 - {int(h):02d}:59")

        period_summary = pastry_sales.groupby('營業時段').agg(
            點心銷售總量=('quantity', 'sum'),
            促銷銷售量=('quantity', lambda x: x[pastry_sales.loc[x.index, '是否促銷'] == '促銷商品 (Y)'].sum())
        ).reset_index()
        period_summary['時段銷售佔比(%)'] = (period_summary['點心銷售總量'] / total_qty * 100).round(2)
        period_summary['該時段促銷佔比(%)'] = (period_summary['促銷銷售量'] / period_summary['點心銷售總量'] * 100).round(2)

        st.subheader("每小時累積銷售動能與四大時段促銷表現")
        fig3, axes = plt.subplots(1, 2, figsize=(14, 4.8))

        # 圖 1
        ax1 = axes[0]
        ax1.bar(hourly_summary['hour'].astype(int).astype(str) + '時', hourly_summary['點心銷售總量'], color='#4C72B0', alpha=0.85)
        ax1.set_title('圖 1：各小時點心銷售總量與累積佔比趨勢', fontsize=12, fontweight='bold')
        ax1.set_xlabel('營業小時')
        ax1.set_ylabel('銷售總量 (個)', color='#4C72B0')
        ax1.tick_params(axis='x', rotation=30)
        ax1.grid(axis='y', linestyle='--', alpha=0.4)

        ax1_sub = ax1.twinx()
        ax1_sub.plot(hourly_summary['hour'].astype(int).astype(str) + '時', hourly_summary['累積銷售佔比(%)'], color='#DD8452', marker='o', linewidth=2.2)
        ax1_sub.axhline(80, color='red', linestyle=':', linewidth=1.2)
        ax1_sub.set_ylabel('累積銷售佔比 (%)', color='#DD8452')
        ax1_sub.set_ylim(0, 110)

        # 圖 2
        ax2_b = axes[1]
        bars2 = ax2_b.bar(period_summary['營業時段'], period_summary['點心銷售總量'], color='#55A868', alpha=0.85)
        ax2_b.set_title('圖 2：四大營業時段銷售總量與促銷佔比', fontsize=12, fontweight='bold')
        ax2_b.set_xlabel('營業時段')
        ax2_b.set_ylabel('銷售總量 (個)')
        ax2_b.tick_params(axis='x', rotation=15)
        ax2_b.grid(axis='y', linestyle='--', alpha=0.4)

        for bar, rate in zip(bars2, period_summary['該時段促銷佔比(%)']):
            h = bar.get_height()
            ax2_b.text(bar.get_x() + bar.get_width() / 2, h + (period_summary['點心銷售總量'].max() * 0.02),
                       f"{int(h):,} 個\n(促銷 {rate}%)", ha='center', va='bottom', fontsize=9, fontweight='bold')
        ax2_b.set_ylim(0, period_summary['點心銷售總量'].max() * 1.2)

        plt.tight_layout()
        st.pyplot(fig3)

        st.info("💡 **關鍵發現**：累積銷售曲線顯示，點心需求高度集中於早間與午間（抵達紅色 80% 門檻線後動能明顯趨緩）；然而下午茶與晚間離峰時段的促銷介入比例偏低，未能有效在打烊前去化剩餘庫存。")

        col_ta, col_tb = st.columns(2)
        with col_ta:
            with st.expander("展開表 A：各小時銷售與累積佔比明細"):
                st.dataframe(hourly_summary[['時間區間', '交易筆數', '點心銷售總量', '單小時銷售佔比(%)', '累積銷售佔比(%)']], use_container_width=True)
        with col_tb:
            with st.expander("展開表 B：四大營業時段與促銷分布"):
                st.dataframe(period_summary, use_container_width=True)


# ==============================================================================
# 章節三：營運建議與效益試算
# ==============================================================================
elif section == "三、營運建議與效益試算":
    st.title("🚀 三、具體營運建議與預期財務效益")

    st.markdown("綜合三大假設的實證數據，我們提出以下三項可立即執行的門市營運優化策略：")

    rec1, rec2, rec3 = st.columns(3)
    with rec1:
        # 【假設一組員修改區 3】：可依假設一最終結論微調此卡片建議
        st.subheader("1. 門市差異化配貨機制")
        st.caption("對應假設一：各門市規模與報廢差異")
        st.markdown("""
        * **問題痛點**：各分店客群結構與去化速度不同，統一配貨標準造成部分分店長期供過於求。
        * **具體行動**：依據各門市歷史銷售轉化率重新分配配貨權重，高報廢門市改採「少量基準＋每週滾動檢討」機制。
        """)
    with rec2:
        st.subheader("2. 動態安全庫存控管")
        st.caption("對應假設二：品項與週期報廢熱力圖")
        st.markdown("""
        * **問題痛點**：部分高單價品項在離峰日維持固定進貨，導致報廢率長期超過 20%。
        * **具體行動**：針對熱力圖中報廢率 > 20% 的高風險品項，下修離峰日初始進貨量（`start_of_day`）**15%～20%**，改採限量供應。
        """)
    with rec3:
        st.subheader("3. 黃金 15:00 出清促銷")
        st.caption("對應假設三：累積銷售 80% 動能轉折點")
        st.markdown("""
        * **問題痛點**：下午茶尾聲至晚間銷售動能驟降，但促銷折扣尚未啟動。
        * **具體行動**：當累積銷售跨越 80% 門檻（約 **15:00～16:00**）時，啟動「**買飲品加購點心享 7 折**」即時促銷，將即將報廢的庫存轉為邊際毛利。
        """)

    st.divider()

    # 互動效益模擬器
    st.subheader("💰 營運改善效益即時試算模擬器")
    st.markdown("拖動下方滑桿，模擬導入「差異化配貨」、「動態進貨」與「離峰促銷」後，可為門市省下的報廢成本：")

    base_waste_cost = float(df_inv['報廢金額'].sum())
    sim_col1, sim_col2 = st.columns([2, 1])

    with sim_col1:
        reduce_pct = st.slider(
            "設定預期報廢量減少比例 (%)",
            min_value=5,
            max_value=50,
            value=25,
            step=5
        )
    with sim_col2:
        saved_cost = base_waste_cost * (reduce_pct / 100)
        new_waste_cost = base_waste_cost - saved_cost
        st.metric(
            label="預估可節省之批發報廢成本",
            value=f"${saved_cost:,.0f}",
            delta=f"報廢成本降至 ${new_waste_cost:,.0f} (-{reduce_pct}%)"
        )

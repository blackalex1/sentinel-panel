import { apiFetch } from "../../api.js";
import { t } from "../../i18n.js";
import { formatBytes } from "../../ui.js";
import { openGlobalTrafficDetailsModal } from "./traffic_modal.js";
import { ui } from "../../../facade/index.js";

let globalTrafficChartInstance = null;

export async function loadGlobalTrafficChart() {
    const canvas = ui.el("dashboard.charts.globalTrafficCanvas");
    if (!canvas) return;
    
    const res = await apiFetch("/panel/api/system/global-traffic");
    if (!res || !res.success) return;
    
    const records = res.obj || [];
    const labels = records.map(r => r.date);
    
    // Determine dynamic unit scaling (B, KB, MB, GB, TB)
    const maxBytes = Math.max(...records.map(r => Math.max(r.up || 0, r.down || 0)), 1);
    
    let unitScale = 1024 * 1024 * 1024; // Default GB
    let unitName = "GB";
    if (maxBytes < 1024 * 1024) {
        unitScale = 1024;
        unitName = "KB";
    } else if (maxBytes < 1024 * 1024 * 1024) {
        unitScale = 1024 * 1024;
        unitName = "MB";
    } else if (maxBytes < 1024 * 1024 * 1024 * 1024) {
        unitScale = 1024 * 1024 * 1024;
        unitName = "GB";
    } else {
        unitScale = 1024 * 1024 * 1024 * 1024;
        unitName = "TB";
    }

    const uploadData = records.map(r => parseFloat(((r.up || 0) / unitScale).toFixed(2)));
    const downloadData = records.map(r => parseFloat(((r.down || 0) / unitScale).toFixed(2)));
    
    const ctx = canvas.getContext("2d");
    
    if (globalTrafficChartInstance) {
        globalTrafficChartInstance.destroy();
    }
    
    const isObsidian = typeof document !== "undefined"
        && document.documentElement?.getAttribute("data-theme") === "obsidian-glass";
    const upBorder = isObsidian ? "#8a92e6" : "#10b981";
    const upStops = isObsidian ? ["rgba(138, 146, 230, 0.55)", "rgba(94, 106, 210, 0.08)"] : ["rgba(16, 185, 129, 0.35)", "rgba(16, 185, 129, 0.02)"];
    const downBorder = isObsidian ? "#38b266" : "#f43f5e";
    const downStops = isObsidian ? ["rgba(56, 178, 102, 0.55)", "rgba(56, 178, 102, 0.08)"] : ["rgba(244, 63, 94, 0.35)", "rgba(244, 63, 94, 0.02)"];

    if (window.Chart) {
        globalTrafficChartInstance = new window.Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: `${t("traffic_upload", "Загрузка")} (${unitName})`,
                        data: uploadData,
                        borderColor: upBorder,
                        backgroundColor: (context) => {
                            const chart = context.chart;
                            const {ctx, chartArea} = chart;
                            if (!chartArea) return upStops[1];
                            const gradient = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
                            gradient.addColorStop(0, upStops[0]);
                            gradient.addColorStop(1, upStops[1]);
                            return gradient;
                        },
                        borderWidth: 1.5,
                        borderRadius: 4,
                        barPercentage: 0.78,
                        categoryPercentage: 0.78
                    },
                    {
                        label: `${t("traffic_download", "Скачивание")} (${unitName})`,
                        data: downloadData,
                        borderColor: downBorder,
                        backgroundColor: (context) => {
                            const chart = context.chart;
                            const {ctx, chartArea} = chart;
                            if (!chartArea) return downStops[1];
                            const gradient = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
                            gradient.addColorStop(0, downStops[0]);
                            gradient.addColorStop(1, downStops[1]);
                            return gradient;
                        },
                        borderWidth: 1.5,
                        borderRadius: 4,
                        barPercentage: 0.78,
                        categoryPercentage: 0.78
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: 'index',
                    intersect: false
                },
                plugins: {
                    legend: {
                        labels: {
                            color: 'rgba(255, 255, 255, 0.75)',
                            font: { family: "'Outfit', 'Inter', 'Segoe UI', sans-serif", size: 12, weight: 600 }
                        }
                    },
                    tooltip: {
                        backgroundColor: 'rgba(14, 16, 23, 0.96)',
                        borderColor: 'rgba(138, 146, 230, 0.32)',
                        borderWidth: 1,
                        titleFont: { family: "'Outfit', 'Inter', 'Segoe UI', sans-serif", size: 12, weight: 600 },
                        bodyFont: { family: "'Outfit', 'Inter', 'Segoe UI', sans-serif", size: 12 },
                        padding: 12,
                        cornerRadius: 8,
                        displayColors: true,
                        callbacks: {
                            label: function(context) {
                                const isUpload = context.datasetIndex === 0;
                                const rec = records[context.dataIndex];
                                const rawBytes = isUpload ? (rec ? rec.up : 0) : (rec ? rec.down : 0);
                                const title = isUpload ? t("traffic_upload", "Загрузка (Up)") : t("traffic_download", "Скачивание (Down)");
                                return ` ${title}: ${formatBytes(rawBytes)}`;
                            },
                            afterBody: function(items) {
                                if (!items || !items.length) return [];
                                const rec = records[items[0].dataIndex];
                                const totalBytes = (rec ? (rec.up || 0) + (rec.down || 0) : 0);
                                return [` ${t("traffic_total_day", "Всего за день")}: ${formatBytes(totalBytes)}`];
                            }
                        }
                    }
                },
                onClick: (event, elements) => {
                    if (elements && elements.length > 0) {
                        const index = elements[0].index;
                        const clickedDate = labels[index];
                        if (clickedDate) {
                            openGlobalTrafficDetailsModal(clickedDate);
                        }
                    }
                },
                onHover: (event, elements) => {
                    if (event.native && event.native.target) {
                        event.native.target.style.cursor = (elements && elements.length > 0) ? 'pointer' : 'default';
                    }
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: {
                            color: 'rgba(255, 255, 255, 0.5)',
                            font: { family: "'Outfit', 'Inter', 'Segoe UI', sans-serif", size: 10 }
                        }
                    },
                    y: {
                        min: 0,
                        suggestedMax: 1,
                        grid: { color: 'rgba(255, 255, 255, 0.03)' },
                        ticks: {
                            color: 'rgba(255, 255, 255, 0.5)',
                            font: { family: "'Outfit', 'Inter', 'Segoe UI', sans-serif", size: 10 },
                            callback: function(value) {
                                return value + ' ' + unitName;
                            }
                        }
                    }
                }
            }
        });
    }

    const btnDetails = ui.el("dashboard.metrics.openTrafficDetailsBtn");
    if (btnDetails && !btnDetails._hasClick) {
        btnDetails._hasClick = true;
        btnDetails.addEventListener("click", () => {
            const todayStr = new Date().toISOString().split("T")[0];
            openGlobalTrafficDetailsModal(todayStr);
        });
    }
}

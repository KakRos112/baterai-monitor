// Formatter functions
function formatRupiah(amount) {
    return new Intl.NumberFormat("id-ID", {
        style: "currency",
        currency: "IDR",
        minimumFractionDigits: 0,
        maximumFractionDigits: 0
    }).format(amount).replace("IDR", "Rp");
}

function formatNumber(num) {
    return new Intl.NumberFormat("id-ID").format(num);
}

// Dashboard JavaScript for Battery Monitor
let currentTimeframe = 'day';
let voltageCurrentChart, powerChart, energyChart;
let refreshInterval;
let chartRefreshInterval;
let connectionCheckInterval;

// Initialize dashboard when page loads
document.addEventListener('DOMContentLoaded', function() {
    initializeCharts();
    changeTimeframe('day');
    startAutoRefresh();
    startChartAutoRefresh();
    startDateTimeUpdater(); // Start real-time clock
    startConnectionMonitoring(); // Start ESP32 connection monitoring
});

// Initialize Chart.js charts
function initializeCharts() {
    // Common chart options for better performance and cleaner look
    const commonOptions = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
            mode: 'index',
            intersect: false,
        },
        elements: {
            point: {
                radius: 0, // Hide individual points for cleaner look
                hoverRadius: 4
            },
            line: {
                tension: 0.1 // Slight curve for smoother lines
            }
        },
        animation: {
            duration: 0 // Disable animations for better performance
        },
        plugins: {
            legend: {
                display: true,
                position: 'top',
                labels: {
                    usePointStyle: true,
                    padding: window.innerWidth < 640 ? 10 : 15,
                    font: {
                        size: window.innerWidth < 640 ? 10 : 12
                    }
                }
            },
            tooltip: {
                enabled: true,
                mode: 'index',
                intersect: false
            }
        },
        scales: {
            x: {
                display: true,
                grid: {
                    display: false
                },
                ticks: {
                    maxTicksLimit: window.innerWidth < 640 ? 5 : 10,
                    font: {
                        size: window.innerWidth < 640 ? 8 : 10
                    }
                }
            },
            y: {
                display: true,
                grid: {
                    color: 'rgba(0,0,0,0.1)'
                },
                ticks: {
                    maxTicksLimit: window.innerWidth < 640 ? 5 : 8,
                    font: {
                        size: window.innerWidth < 640 ? 8 : 10
                    }
                }
            }
        }
    };

    // Voltage & Current Chart
    const voltageCurrentCtx = document.getElementById('voltageCurrentChart').getContext('2d');
    voltageCurrentChart = new Chart(voltageCurrentCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: 'Voltage (V)',
                    data: [],
                    borderColor: 'rgb(54, 162, 235)',
                    backgroundColor: 'rgba(54, 162, 235, 0.1)',
                    borderWidth: 2,
                    fill: false,
                    yAxisID: 'y'
                },
                {
                    label: 'Current (A)',
                    data: [],
                    borderColor: 'rgb(255, 99, 132)',
                    backgroundColor: 'rgba(255, 99, 132, 0.1)',
                    borderWidth: 2,
                    fill: false,
                    yAxisID: 'y1'
                }
            ]
        },
        options: {
            ...commonOptions,
            scales: {
                x: {
                    display: true,
                    title: {
                        display: true,
                        text: 'Time'
                    },
                    ticks: {
                        maxTicksLimit: 10 // Limit x-axis labels for cleaner look
                    }
                },
                y: {
                    type: 'linear',
                    display: true,
                    position: 'left',
                    title: {
                        display: true,
                        text: 'Voltage (V)'
                    }
                },
                y1: {
                    type: 'linear',
                    display: true,
                    position: 'right',
                    title: {
                        display: true,
                        text: 'Current (A)'
                    },
                    grid: {
                        drawOnChartArea: false,
                    },
                }
            }
        }
    });

    // Power Chart
    const powerCtx = document.getElementById('powerChart').getContext('2d');
    powerChart = new Chart(powerCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: 'Power (W)',
                data: [],
                borderColor: 'rgb(255, 206, 86)',
                backgroundColor: 'rgba(255, 206, 86, 0.1)',
                borderWidth: 2,
                fill: true
            }]
        },
        options: {
            ...commonOptions,
            scales: {
                x: {
                    display: true,
                    title: {
                        display: true,
                        text: 'Time'
                    },
                    ticks: {
                        maxTicksLimit: 10
                    }
                },
                y: {
                    display: true,
                    title: {
                        display: true,
                        text: 'Power (W)'
                    }
                }
            }
        }
    });

    // Energy Chart
    const energyCtx = document.getElementById('energyChart').getContext('2d');
    energyChart = new Chart(energyCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: 'Energy (kWh)',
                data: [],
                borderColor: 'rgb(75, 192, 192)',
                backgroundColor: 'rgba(75, 192, 192, 0.1)',
                borderWidth: 2,
                fill: true
            }]
        },
        options: {
            ...commonOptions,
            scales: {
                x: {
                    display: true,
                    title: {
                        display: true,
                        text: 'Time'
                    },
                    ticks: {
                        maxTicksLimit: 10
                    }
                },
                y: {
                    display: true,
                    title: {
                        display: true,
                        text: 'Energy (kWh)'
                    }
                }
            }
        }
    });
}

// Change timeframe and update data
function changeTimeframe(timeframe) {
    currentTimeframe = timeframe;
    
    // Update button states
    document.querySelectorAll('[id^="btn-"]').forEach(btn => {
        btn.classList.remove('bg-blue-500', 'text-white');
        btn.classList.add('text-blue-500', 'border-blue-500');
    });
    
    const activeBtn = document.getElementById(`btn-${timeframe}`);
    activeBtn.classList.remove('text-blue-500', 'border-blue-500');
    activeBtn.classList.add('bg-blue-500', 'text-white');
    
    // Fetch and update data
    fetchData();
}

// Fetch data from API
async function fetchData() {
    try {
        updateConnectionStatus('connecting');
        
        // Build URL with custom date range if applicable
        let url = `/api/data?timeframe=${currentTimeframe}`;
        if (currentTimeframe === 'custom') {
            const fromDate = document.getElementById('from-date').value;
            const toDate = document.getElementById('to-date').value;
            if (fromDate && toDate) {
                url += `&from=${fromDate}&to=${toDate}`;
            }
        }
        
        // Fetch chart data
        const response = await fetch(url);
        const result = await response.json();
        
        if (result.status === 'success') {
            updateCharts(result.data);
            updateConnectionStatus('connected');
        } else {
            console.error('API Error:', result.message);
            updateConnectionStatus('error');
        }
        
        // Fetch current stats
        await fetchStats();
        
        // Fetch daily energy
        await fetchDailyEnergy();
        
        // Fetch period summary for timeframes other than day
        await fetchPeriodSummary();
        
    } catch (error) {
        console.error('Fetch error:', error);
        updateConnectionStatus('error');
    }
}

// Fetch chart data only (without updating monitoring cards)
async function fetchChartDataOnly() {
    try {
        updateConnectionStatus('connecting');
        
        // Build URL with custom date range if applicable
        let url = `/api/data?timeframe=${currentTimeframe}`;
        if (currentTimeframe === 'custom') {
            const fromDate = document.getElementById('from-date').value;
            const toDate = document.getElementById('to-date').value;
            if (fromDate && toDate) {
                url += `&from=${fromDate}&to=${toDate}`;
            }
        }
        
        // Fetch chart data
        const response = await fetch(url);
        const result = await response.json();
        
        if (result.status === 'success') {
            updateCharts(result.data);
            updateConnectionStatus('connected');
        } else {
            console.error('API Error:', result.message);
            updateConnectionStatus('error');
        }
        
        // Also fetch period summary for non-day timeframes
        await fetchPeriodSummary();
        
    } catch (error) {
        console.error('Chart fetch error:', error);
        updateConnectionStatus('error');
    }
}

// Fetch monitoring cards only (without updating charts)
async function fetchMonitoringCards() {
    try {
        updateConnectionStatus('connecting');
        
        // Fetch current stats
        await fetchStats();
        
        // Fetch daily energy
        await fetchDailyEnergy();
        
        updateConnectionStatus('connected');
        
    } catch (error) {
        console.error('Monitoring cards fetch error:', error);
        updateConnectionStatus('error');
    }
}

// Fetch current statistics
async function fetchStats() {
    try {
        const response = await fetch('/api/stats');
        const result = await response.json();
        
        if (result.status === 'success' && result.latest_reading) {
            const latest = result.latest_reading;
            document.getElementById('current-voltage').textContent = latest.voltage.toFixed(2);
            document.getElementById('current-current').textContent = latest.current.toFixed(2);
            document.getElementById('current-power').textContent = latest.power.toFixed(2);
            document.getElementById('total-records').textContent = result.total_records.toLocaleString();
        }
    } catch (error) {
        console.error('Stats fetch error:', error);
    }
}

// Fetch daily energy consumption
async function fetchDailyEnergy() {
    try {
        const response = await fetch('/api/daily-energy');
        const result = await response.json();
        
        if (result.status === 'success') {
            const dailyEnergyKwh = result.daily_energy_kwh;
            document.getElementById('daily-energy').textContent = dailyEnergyKwh.toFixed(3);
            
            // Calculate daily cost (Rp1550/kWh)
            const ratePerKwh = 1550;
            const dailyCost = dailyEnergyKwh * ratePerKwh;
            document.getElementById('daily-cost').textContent = formatRupiah(dailyCost);
        }
    } catch (error) {
        console.error('Daily energy fetch error:', error);
    }
}

// Fetch period summary (total kWh and revenue for selected timeframe)
async function fetchPeriodSummary() {
    try {
        // Only fetch period summary for timeframes other than 'day'
        if (currentTimeframe === 'day') {
            // Hide period summary, show daily energy
            document.getElementById('period-summary-card').style.display = 'none';
            document.getElementById('daily-energy-card').style.display = 'block';
            document.getElementById('daily-cost-card').style.display = 'block';
            return;
        }
        
        let url = `/api/period-summary?timeframe=${currentTimeframe}`;
        
        // Add custom date range if applicable
        if (currentTimeframe === 'custom') {
            const fromDate = document.getElementById('from-date').value;
            const toDate = document.getElementById('to-date').value;
            if (fromDate && toDate) {
                url += `&from=${fromDate}&to=${toDate}`;
            }
        }
        
        const response = await fetch(url);
        const result = await response.json();
        
        if (result.status === 'success') {
            // Show period summary, hide daily energy
            document.getElementById('period-summary-card').style.display = 'block';
            document.getElementById('daily-energy-card').style.display = 'none';
            document.getElementById('daily-cost-card').style.display = 'none';
            
            // Update period summary display
            document.getElementById('period-label').textContent = result.period_label;
            document.getElementById('period-energy').textContent = result.total_energy_kwh.toFixed(3);
            document.getElementById('period-revenue').textContent = formatRupiah(result.total_revenue_rp);
        }
    } catch (error) {
        console.error('Period summary fetch error:', error);
    }
}

// Update charts with new data
function updateCharts(data) {
    if (!data || data.length === 0) {
        // Clear charts if no data
        voltageCurrentChart.data.labels = [];
        voltageCurrentChart.data.datasets[0].data = [];
        voltageCurrentChart.data.datasets[1].data = [];
        voltageCurrentChart.update();
        
        powerChart.data.labels = [];
        powerChart.data.datasets[0].data = [];
        powerChart.update();
        
        energyChart.data.labels = [];
        energyChart.data.datasets[0].data = [];
        energyChart.update();
        
        return;
    }
    
    // Process data for charts with optimization
    let processedData = data;
    
    // Limit data points for better performance and visualization
    const maxDataPoints = 500;
    if (data.length > maxDataPoints) {
        const step = Math.ceil(data.length / maxDataPoints);
        processedData = data.filter((item, index) => index % step === 0);
        // Always include the last data point
        if (data.length > 0 && processedData[processedData.length - 1] !== data[data.length - 1]) {
            processedData.push(data[data.length - 1]);
        }
    }
    
    const labels = processedData.map(item => {
        // Use timestamp field (Jakarta timezone) instead of created_at
        const timestamp = item.timestamp || item.created_at;
        // Parse the Jakarta timestamp directly without timezone conversion
        const timeParts = timestamp.split(' ')[1]; // Get "18:32:01" part
        const hourMinute = timeParts.substring(0, 5); // Get "18:32"
        
        if (currentTimeframe === 'day') {
            return hourMinute;
        } else {
            const datePart = timestamp.split(' ')[0]; // Get "2025-09-14"
            return datePart + ' ' + hourMinute;
        }
    });
    
    const voltageData = processedData.map(item => item.voltage);
    const currentData = processedData.map(item => item.current);
    const powerData = processedData.map(item => item.power);
    const energyData = processedData.map(item => item.energy_kwh);
    
    // Update Voltage & Current Chart with animation disabled for better performance
    voltageCurrentChart.data.labels = labels;
    voltageCurrentChart.data.datasets[0].data = voltageData;
    voltageCurrentChart.data.datasets[1].data = currentData;
    voltageCurrentChart.update('none'); // Disable animation for smoother updates
    
    // Update Power Chart
    powerChart.data.labels = labels;
    powerChart.data.datasets[0].data = powerData;
    powerChart.update('none');
    
    // Update Energy Chart
    energyChart.data.labels = labels;
    energyChart.data.datasets[0].data = energyData;
    energyChart.update('none');
}

// Update connection status indicator
function updateConnectionStatus(status) {
    const statusElement = document.getElementById('connection-status');
    
    // Remove all possible classes
    statusElement.classList.remove(
        'bg-green-100', 'text-green-800',
        'bg-yellow-100', 'text-yellow-800', 
        'bg-red-100', 'text-red-800',
        'bg-gray-100', 'text-gray-800'
    );
    
    switch (status) {
        case 'connected':
            statusElement.textContent = 'Connected';
            statusElement.classList.add('bg-green-100', 'text-green-800');
            break;
        case 'connecting':
            statusElement.textContent = 'Connecting...';
            statusElement.classList.add('bg-yellow-100', 'text-yellow-800');
            break;
        case 'error':
            statusElement.textContent = 'Error';
            statusElement.classList.add('bg-red-100', 'text-red-800');
            break;
        default:
            statusElement.textContent = 'Unknown';
            statusElement.classList.add('bg-gray-100', 'text-gray-800');
    }
}

// Start auto refresh
function startAutoRefresh() {
    // Refresh monitoring cards every 2 seconds to sync with ESP32 data transmission
    refreshInterval = setInterval(() => {
        fetchMonitoringCards();
    }, 2000);
    
    const statusElement = document.getElementById('auto-refresh-status');
    statusElement.textContent = 'Enabled';
    statusElement.classList.remove('bg-gray-100', 'text-gray-800');
    statusElement.classList.add('bg-green-100', 'text-green-800');
}

// Stop auto refresh
function stopAutoRefresh() {
    if (refreshInterval) {
        clearInterval(refreshInterval);
        refreshInterval = null;
    }
    
    const statusElement = document.getElementById('auto-refresh-status');
    statusElement.textContent = 'Disabled';
    statusElement.classList.remove('bg-green-100', 'text-green-800');
    statusElement.classList.add('bg-gray-100', 'text-gray-800');
}

// Start chart auto refresh (every 30 seconds)
function startChartAutoRefresh() {
    // Refresh charts every 30 seconds to avoid dense chart lines
    chartRefreshInterval = setInterval(() => {
        fetchChartDataOnly();
    }, 30000);
}

// Stop chart auto refresh
function stopChartAutoRefresh() {
    if (chartRefreshInterval) {
        clearInterval(chartRefreshInterval);
        chartRefreshInterval = null;
    }
}

// Manual refresh function
function refreshData() {
    fetchData(); // Full refresh including both cards and charts
}

// Toggle auto refresh
function toggleAutoRefresh() {
    if (refreshInterval) {
        stopAutoRefresh();
        stopChartAutoRefresh();
    } else {
        startAutoRefresh();
        startChartAutoRefresh();
    }
}

// Month range selection functions
let currentDateRange = null;

function handleMonthRangeChange() {
    const monthFrom = document.getElementById('month-from').value;
    const monthTo = document.getElementById('month-to').value;
    
    if (monthFrom && monthTo) {
        if (monthFrom > monthTo) {
            alert('Start month cannot be later than end month!');
            return;
        }
        
        // Clear predefined timeframe buttons
        clearTimeframeButtons();
        
        currentDateRange = {
            from: monthFrom + '-01', // First day of month
            to: getLastDayOfMonth(monthTo)
        };
        currentTimeframe = 'custom';
        fetchDataWithCustomRange();
        
    } else if (monthFrom && !monthTo) {
        // Single month selection
        clearTimeframeButtons();
        
        currentDateRange = {
            from: monthFrom + '-01',
            to: getLastDayOfMonth(monthFrom)
        };
        currentTimeframe = 'custom';
        fetchDataWithCustomRange();
    }
}

function getLastDayOfMonth(monthStr) {
    const [year, month] = monthStr.split('-');
    const lastDay = new Date(year, month, 0).getDate();
    return `${monthStr}-${lastDay.toString().padStart(2, '0')}`;
}

function clearMonthRange() {
    document.getElementById('month-from').value = '';
    document.getElementById('month-to').value = '';
    currentDateRange = null;
    
    // Return to default timeframe and only refresh charts
    currentTimeframe = 'day';
    
    // Update button states
    document.querySelectorAll('[id^="btn-"]').forEach(btn => {
        btn.classList.remove('bg-blue-500', 'text-white');
        btn.classList.add('text-blue-500', 'border-blue-500');
    });
    
    const activeBtn = document.getElementById('btn-day');
    activeBtn.classList.remove('text-blue-500', 'border-blue-500');
    activeBtn.classList.add('bg-blue-500', 'text-white');
    
    // Only fetch chart data, don't update monitoring cards
    fetchChartDataOnly();
}

function clearTimeframeButtons() {
    document.querySelectorAll('[id^="btn-"]').forEach(btn => {
        btn.classList.remove('bg-blue-500', 'text-white');
        btn.classList.add('border-blue-500', 'text-blue-500');
    });
}

function fetchDataWithCustomRange() {
    if (!currentDateRange) return;
    
    const url = `/api/data?from=${currentDateRange.from}&to=${currentDateRange.to}`;
    
    fetch(url)
        .then(response => response.json())
        .then(data => {
            if (data.status === 'success') {
                updateCharts(data.data);
                updateMetrics(data.data);
                updateSystemStatus(data);
            } else {
                console.error('Error fetching custom range data:', data.message);
            }
        })
        .catch(error => {
            console.error('Error:', error);
            updateConnectionStatus('error');
        });
}

// Real-time Date and Time Functions
function startDateTimeUpdater() {
    updateDateTime(); // Initial update
    setInterval(updateDateTime, 1000); // Update every second
}

function updateDateTime() {
    const now = new Date();
    
    // Format time: HH:MM:SS
    const timeString = now.toLocaleTimeString('id-ID', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
    });
    
    // Indonesian day names
    const dayNames = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
    
    // Indonesian month names (abbreviated)
    const monthNames = [
        'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun',
        'Jul', 'Ags', 'Sep', 'Okt', 'Nov', 'Des'
    ];
    
    const dayName = dayNames[now.getDay()];
    const day = now.getDate();
    const monthName = monthNames[now.getMonth()];
    const year = now.getFullYear();
    
    // Format date: Selasa, 14 September 2025
    const dateString = `${dayName}, ${day} ${monthName} ${year}`;
    
    // Update DOM elements
    const timeElement = document.getElementById('current-time');
    const dateElement = document.getElementById('current-date');
    
    if (timeElement && dateElement) {
        timeElement.textContent = timeString;
        dateElement.textContent = dateString;
    }
}

// Connection Status Monitoring Functions
function startConnectionMonitoring() {
    // Check connection status immediately
    checkConnectionStatus();
    
    // Then check every 10 seconds
    connectionCheckInterval = setInterval(() => {
        checkConnectionStatus();
    }, 10000);
}

function checkConnectionStatus() {
    fetch('/api/connection-status', {
        headers: {
            'Cache-Control': 'no-cache'
        }
    })
    .then(response => response.json())
    .then(data => {
        updateConnectionUI(data);
    })
    .catch(error => {
        updateConnectionUI({
            status: 'error',
            connected: false,
            message: 'Gagal mengecek status koneksi'
        });
    });
}

function updateConnectionUI(data) {
    const connectionStatus = document.getElementById('connection-status');
    
    if (!connectionStatus) {
        console.error('Connection status element not found');
        return;
    }
    
    // Reset classes - this targets the footer connection status span
    connectionStatus.className = 'px-2 py-1 text-xs font-medium rounded-full';
    
    if (data.connected) {
        // Connected - Green
        connectionStatus.classList.add('bg-green-100', 'text-green-800');
        connectionStatus.textContent = '🟢 Connected';
    } else if (data.status === 'no_data') {
        // No data - Gray
        connectionStatus.classList.add('bg-gray-100', 'text-gray-800');
        connectionStatus.textContent = '⚪ No Data';
    } else if (data.status === 'error') {
        // Error - Red
        connectionStatus.classList.add('bg-red-100', 'text-red-800');
        connectionStatus.textContent = '🔴 Error';
    } else {
        // Disconnected - Orange
        connectionStatus.classList.add('bg-orange-100', 'text-orange-800');
        const offlineTime = data.offline_duration || 'unknown';
        connectionStatus.textContent = `🟠 Offline (${offlineTime})`;
    }
    
    // Show notification for long disconnections
    if (data.status === 'disconnected' && data.offline_minutes && data.offline_minutes > 10) {
        showDisconnectionNotification(data);
    }
}

function showDisconnectionNotification(data) {
    // Only show notification once per session to avoid spam
    if (sessionStorage.getItem('disconnection-notified')) return;
    
    // Create notification popup
    const notification = document.createElement('div');
    notification.className = 'fixed top-4 right-4 bg-red-500 text-white px-4 py-3 rounded-lg shadow-lg z-50 max-w-sm';
    notification.innerHTML = `
        <div class="flex items-center">
            <span class="mr-2">⚠️</span>
            <div class="flex-1">
                <div class="font-semibold">ESP32 Disconnected</div>
                <div class="text-sm">Last data: ${data.offline_duration} ago</div>
            </div>
            <button onclick="this.parentElement.parentElement.remove()" class="ml-2 text-white hover:text-gray-200">✕</button>
        </div>
    `;
    
    document.body.appendChild(notification);
    
    // Auto-remove after 10 seconds
    setTimeout(() => {
        if (notification.parentElement) {
            notification.remove();
        }
    }, 10000);
    
    // Mark as notified for this session
    sessionStorage.setItem('disconnection-notified', 'true');
}

function stopConnectionMonitoring() {
    if (connectionCheckInterval) {
        clearInterval(connectionCheckInterval);
        connectionCheckInterval = null;
    }
}
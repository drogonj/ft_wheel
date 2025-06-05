import { getCookie } from "./utils.js";

window.addEventListener('pageshow', () => {
    hideLoadingIndicator();
});

document.addEventListener('DOMContentLoaded', () => {
    const menuToggle = document.querySelector('.menu-toggle');
    const sideMenu = document.querySelector('.side-menu');

    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('showNotification') === 'true') {
        showModeChangeNotification(getCurrentMode());
    }

    menuToggle.addEventListener('click', () => {
        menuToggle.classList.toggle('open');
        sideMenu.classList.toggle('open');
    });
    
    document.addEventListener('click', (e) => {
        if (!sideMenu.contains(e.target) && !menuToggle.contains(e.target) && sideMenu.classList.contains('open')) {
            sideMenu.classList.remove('open');
            menuToggle.classList.remove('open');
        }
    });
    
    const currentMode = getCurrentMode();
    console.log(`Mode actuel détecté: ${currentMode}`);
    
    
    const menuItems = document.querySelectorAll('.menu-item');
    menuItems.forEach(item => {
        item.classList.remove('active');
    });
    
    const activeMenuItem = document.querySelector(`.menu-item[data-option="${currentMode}"]`);
    if (activeMenuItem) {
        activeMenuItem.classList.add('active');
    } else {
        const defaultMenuItem = document.querySelector('.menu-item[data-option="standard"]');
        if (defaultMenuItem) {
            defaultMenuItem.classList.add('active');
        }
    }
    
    menuItems.forEach(item => {
        item.addEventListener('click', async () => {
            const option = item.getAttribute('data-option');
            if (option === 'history') {
                return;
            }
            
            menuItems.forEach(i => i.classList.remove('active'));
            item.classList.add('active');
            console.log(`Option sélectionnée: ${option}`);
            showLoadingIndicator();
            
            try {
				const response = await fetch('/change_wheel_config/', {
					method: 'POST',
					headers: {
						'Content-Type': 'application/json',
						'X-CSRFToken': getCookie('csrftoken')
					},
					body: JSON.stringify({ mode: option })
				});
				
				if (response.ok) {
					window.location.href = `/?mode=${option}&showNotification=true&t=${Date.now()}`;
				} else {
					console.error('Erreur lors du changement de mode:', response.statusText);
					hideLoadingIndicator();
				}
			} catch (error) {
				console.error('Erreur lors du changement de mode:', error);
				hideLoadingIndicator();
			}
        });
    });
});

function getCurrentMode() {
    // Check for /history/ route and return 'history' if present
    if (window.location.pathname.includes('/history')) {
        return 'history';
    }
    const urlParams = new URLSearchParams(window.location.search);
    const mode = urlParams.get('mode');
    
    if (mode && ['standard', 'safe', 'risky', 'extreme'].includes(mode)) {
        return mode;
    }
    
    return 'standard';
}

function showLoadingIndicator() {
    if (document.querySelector('.loading-indicator')) return;
    
    const loadingIndicator = document.createElement('div');
    loadingIndicator.className = 'loading-indicator';
    loadingIndicator.innerHTML = `
        <div class="loading-spinner"></div>
        <div class="loading-text">Chargement de la roue...</div>
    `;
    document.body.appendChild(loadingIndicator);
}

function hideLoadingIndicator() {
    const loadingIndicator = document.querySelector('.loading-indicator');
    if (loadingIndicator) {
        loadingIndicator.remove();
    }
}

function showModeChangeNotification(mode) {
    if (!mode || mode === 'history') return;
    const existingNotification = document.querySelector('.mode-notification');
    if (existingNotification) {
        existingNotification.remove();
    }
    
    const notification = document.createElement('div');
    notification.className = 'mode-notification';
    
    let modeText;
    switch (mode) {
        case 'safe':
            modeText = 'Mode Safe activé - Plus de chances de gagner!';
            break;
        case 'standard':
            modeText = 'Mode Standard activé - Équilibré!';
            break;
        case 'risky':
            modeText = 'Mode Risqué activé - Prêt à tout perdre?';
            break;
        case 'extreme':
            modeText = 'Mode Extrême activé - La chance est contre vous!';
            break;
        default:
            modeText = `Mode ${mode} activé!`;
    }
    
    notification.textContent = modeText;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.classList.add('show');
    }, 100);
    
    setTimeout(() => {
        notification.classList.remove('show');
        setTimeout(() => {
            notification.remove();
        }, 500);
    }, 3000);
}

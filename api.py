import logging
import re
import json
from flask import Flask, jsonify, request
from curl_cffi import requests

app = Flask(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - [%(levelname)s] - %(message)s')
logger = logging.getLogger("BrX-Sports-Engine")

class MegafuteManager:
    def __init__(self):
        self.base_url = "https://megafute.live"
        self.session = requests.Session()
        self.logged_in = False
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 12; Moto G22) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
        }

    def login(self):
        try:
            logger.info("Capturando CSRF do Alpine.js...")
            response = self.session.get(f"{self.base_url}/login", headers=self.headers, impersonate="chrome110")
            csrf_match = re.search(r"csrf_token:\s*'([a-f0-9]{64})'", response.text)
            
            if not csrf_match:
                csrf_match = re.search(r'csrf_token" value="(.*?)"', response.text)

            if not csrf_match: return False

            token = csrf_match.group(1)
            payload = {
                "email": "maggidev@protonmail.com",
                "password": "92477023A",
                "remember": False,
                "csrf_token": token
            }

            api_headers = {
                "Accept": "application/json, text/plain, */*",
                "Content-Type": "application/json",
                "Origin": self.base_url,
                "Referer": f"{self.base_url}/login",
                "X-Requested-With": "XMLHttpRequest"
            }

            login_res = self.session.post(f"{self.base_url}/api/login", headers=api_headers, json=payload, impersonate="chrome110")
            
            if login_res.status_code == 200:
                logger.info("Login efetuado com sucesso!")
                self.logged_in = True
                return True
        except Exception as e:
            logger.error(f"Erro no login: {e}")
        return False

    def get_dashboard(self):
        if not self.logged_in and not self.login():
            return {"error": "auth_failed"}
        try:
            r = self.session.get(self.base_url, impersonate="chrome110")
            html = r.text
            ao_vivo_block = re.search(r'Ao vivo agora(.*?)Canais', html, re.DOTALL | re.IGNORECASE)
            proximas_block = re.search(r'Próximas Partidas(.*?)</section>', html, re.DOTALL | re.IGNORECASE)

            return {
                "ao_vivo": self._parse_ao_vivo(ao_vivo_block.group(1)) if ao_vivo_block else [],
                "proximas": self._parse_proximas(proximas_block.group(1)) if proximas_block else []
            }
        except Exception as e:
            logger.error(f"Erro no scrap: {e}")
            return {"error": "scrap_failed"}

    def _parse_ao_vivo(self, snippet):
        jogos = []
        pattern = r'href="(.*?)".*?text-slate-400">(.*?)<\/span>.*?src="(.*?)".*?src="(.*?)"'
        matches = re.findall(pattern, snippet, re.DOTALL)
        for url, hora, img1, img2 in matches:
            titulo = url.split('/')[-1].replace('assistir-', '').replace('-ao-vivo', '').replace('-', ' ').title()
            jogos.append({
                "titulo": titulo,
                "url": url,
                "horario": hora,
                "capas": [img1, img2],
                "tipo": "LIVE"
            })
        return jogos

    def _parse_proximas(self, snippet):
        proximas = []
        pattern = r'href="(.*?)".*?uppercase text-slate-500">(.*?)<\/p>.*?src="(.*?)".*?src="(.*?)".*?leading-tight">\s*(.*?)\s*<\/h4>.*?<span>(.*?)<\/span>'
        matches = re.findall(pattern, snippet, re.DOTALL)
        for url, camp, img1, img2, times, data_hora in matches:
            proximas.append({
                "campeonato": camp.strip(),
                "titulo": times.replace('<span class="text-white/20 mx-1">-</span>', ' x ').strip(),
                "url": url,
                "capas": [img1, img2],
                "data_hora": data_hora.strip()
            })
        return proximas

    def extract_m3u8(self, target_url):
        if not self.logged_in and not self.login():
            return None
        
        try:
            logger.info(f"Extraindo stream de: {target_url}")
            res = self.session.get(target_url, impersonate="chrome110")
            p_id_match = re.search(r'player\?id=([\w-]+)', res.text)
            
            if not p_id_match:
                logger.warning("ID do player não encontrado na página.")
                return None
            
            p_id = p_id_match.group(1)
            p_url = f"{self.base_url}/player?id={p_id}"
            
            res_p = self.session.get(p_url, headers={"Referer": target_url}, impersonate="chrome110")
            
            m3u8_pattern = r'["\'](https?://[a-z0-9.]+\.mgf\.lat/(?:live|stream)/.*?\.m3u8.*?)["\']'
            m3u8_match = re.search(m3u8_pattern, res_p.text)
            
            if m3u8_match:
                stream_url = m3u8_match.group(1).replace("\\/", "/")
                logger.info(f"Stream localizada: {stream_url}")
                return stream_url
            
            return None
        except Exception as e:
            logger.error(f"Falha na extração de m3u8: {e}")
            return None

manager = MegafuteManager()

@app.route('/')
def health_check():
    return jsonify({
        "status": "online",
        "message": "API Rodando 🟢",
        "version": "1.0"
    }), 200

@app.route('/dashboard')
def get_data():
    return jsonify(manager.get_dashboard())

@app.route('/stream')
def get_stream():
    url = request.args.get('url')
    if not url: return jsonify({"error": "url missing"}), 400
    
    m3u8 = manager.extract_m3u8(url)
    if m3u8:
        return jsonify({
            "status": "success", 
            "m3u8": m3u8,
            "msg": "Use o mesmo User-Agent da API no seu player Android"
        })
    
    return jsonify({"status": "error", "message": "Link não encontrado ou jogo offline"}), 404

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5000)

// Halo Tide. Purely visual, driven by the public Spicetify playback clock.
// No audio capture, network traffic, credentials or storage.
(() => {
    const id = 'halo-tide';
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let canvas, previous = '', last = -Infinity;
    function install() {
        if (!globalThis.Spicetify?.Player?.getProgress || !document.body) {
            setTimeout(install, 700);
            return;
        }
        if (document.getElementById(id)) return;
        canvas = document.createElement('canvas');
        canvas.id = id;
        canvas.setAttribute('aria-hidden','true');
        canvas.style.cssText = 'position:fixed;pointer-events:none;left:0;bottom:0;width:100%;height:24px;z-index:1000';
        document.body.appendChild(canvas);
        requestAnimationFrame(draw);
    }
    function draw(now) {
        if (!canvas.isConnected) return;
        requestAnimationFrame(draw);
        if (document.hidden || now-last < 33) return;
        last = now;
        const player = globalThis.Spicetify?.Player;
        if (!player?.getDuration || !player.isPlaying) return;
        const duration = Number(player.getDuration());
        const position = Math.max(0, Number(player.getProgress()));
        const w = canvas.clientWidth, h = 24, dpr = Math.min(devicePixelRatio || 1, 2);
        const key = [w,dpr,position,duration,reduced.matches].join('/');
        if (!w || key === previous) return;
        previous = key;
        if (canvas.width !== Math.round(w*dpr) || canvas.height !== Math.round(h*dpr)) {
            canvas.width = Math.round(w*dpr);
            canvas.height = Math.round(h*dpr);
        }
        const c = canvas.getContext('2d');
        c.setTransform(dpr,0,0,dpr,0,0);
        c.clearRect(0,0,w,h);
        if (!(duration > 0) || !Number.isFinite(position)) return;
        const head = Math.min(1,position/duration)*w;
        const color = getComputedStyle(document.documentElement).getPropertyValue('--spice-button').trim() || '#7ef7e7';
        c.strokeStyle = color;
        c.lineWidth = 2;
        c.globalAlpha = .9;
        c.beginPath();
        c.moveTo(0,h-1);
        c.lineTo(head,h-1);
        c.stroke();
        if (reduced.matches) return;
        const t = position/1000;
        const phase = t*2.2;
        const radius = Math.min(200,w*.23);
        c.lineWidth = 1;
        for (let j=0; j<9; j++) {
            c.beginPath();
            for (let k=-64;k<=64;k++) {
                const u=k/64;
                const x=head+u*radius;
                const envelope=(1-u*u)**3;
                const a=9+5*Math.sin(phase+u*6+j*.24)+3*Math.cos(phase*.42-u*13+j*.6);
                const y=h-1-envelope*a;
                if(k===-64)c.moveTo(x,y);
                else c.lineTo(x,y);
            }
            c.globalAlpha=.11+j*.035;
            c.stroke();
        }
        const glow=c.createRadialGradient(head,h,0,head,h,24);
        glow.addColorStop(0,color);
        glow.addColorStop(1,'transparent');
        c.globalAlpha=.85;
        c.fillStyle=glow;
        c.fillRect(head-24,0,48,h);
        c.globalAlpha=1;
        c.fillStyle='white';
        c.beginPath();
        c.arc(head,h-2,2,0,Math.PI*2);
        c.fill();
    }
    install();
})();

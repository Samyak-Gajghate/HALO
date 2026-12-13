import Cairo from 'cairo';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const bus = 'org.example.Halo1.Core';
const path = '/org/example/Halo1/Core';
const sides = ['top','right','bottom','left'];

export default class HaloExtension extends Extension {
    enable() {
        this.indicator = new PanelMenu.Button(0.5, 'Halo');
        const box = new St.BoxLayout();
        box.add_child(new St.Icon({icon_name:'audio-x-generic-symbolic',style_class:'system-status-icon'}));
        this.line = new St.Label({visible:false, y_align:Clutter.ActorAlign.CENTER,
            style:'max-width:240px; padding-left:6px; padding-right:6px;'});
        this.line.clutter_text.set_single_line_mode(true);
        this.line.clutter_text.set_ellipsize(3);
        box.add_child(this.line);
        this.indicator.add_child(box);
        this.panelExpiry = 0;
        this.lineSignal = Gio.DBus.session.signal_subscribe('org.example.Halo1.Window',
            'org.example.Halo1.Window', 'PanelLine', '/org/example/Halo1/Window', null,
            Gio.DBusSignalFlags.NONE, (_conn,_sender,_path,_iface,_name,args) => {
                if (args.is_of_type(new GLib.VariantType('(s)'))) this.setLine(args.deepUnpack()[0]);
            });
        Main.panel.addToStatusArea(this.uuid, this.indicator);
        this.indicator.hide();
        this.appWatch = Gio.bus_watch_name(Gio.BusType.SESSION, 'org.example.Halo1.Window',
            Gio.BusNameWatcherFlags.NONE, (_conn,_name,owner) => this.attachPlayer(owner), () => this.detachPlayer());
        this.captions = [];
        this.expiry = 0;
        this.captionSignal = Gio.DBus.session.signal_subscribe('org.example.Halo1.Window',
            'org.example.Halo1.Window', 'Caption', '/org/example/Halo1/Window', null,
            Gio.DBusSignalFlags.NONE, (_conn,_sender,_path,_iface,_name,args) => {
                const [text, display] = args.deepUnpack();
                this.showCaption(text, display);
            });
        this.sessionChanged = Main.sessionMode.connect('updated', () => {this.clearCaptions(); this.setLine('');});
        this.rimSources = [];
        this.lastRim = 0;
        this.pendingRim = null;
        this.drawTimer = 0;
        this.rimSignal = Gio.DBus.session.signal_subscribe('org.example.Halo1.Window',
            'org.example.Halo1.Window', 'RimFrame', '/org/example/Halo1/Window', null,
            Gio.DBusSignalFlags.NONE, (_conn,_sender,_path,_iface,_name,args) => {
                if (!args.is_of_type(new GLib.VariantType('(a(iddddddd))'))) return;
                const data=args.get_child_value(0);
                if (data.n_children() > 96) return;
                this.lastRim = GLib.get_monotonic_time();
                // Discard stale frames instead of letting repaints block shell input.
                this.pendingRim = data;
                if (!this.drawTimer) {
                    this.drawTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT_IDLE, 48, () => {
                        this.drawTimer = 0;
                        const latest = this.pendingRim;
                        this.pendingRim = null;
                        if (latest && this.actions) this.showRims(latest.deepUnpack());
                        return GLib.SOURCE_REMOVE;
                    });
                }
            });
        this.staleTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
            if (this.rimSources.length && GLib.get_monotonic_time()-this.lastRim > 1800000)
                this.showRims([]);
            return GLib.SOURCE_CONTINUE;
        });
        this.actors = [];
        this.errors = 0;
        this.pulse = 0;
        this.ambientTimer = 0;
        this.connected = false;
        this.level = 0;
        this.options = {edges:sides, thickness:0.03, core:0.5, halo:0.35};
        this.color = '#89cddd';
        this.rebuild();
        this.focusIndex = -1;
        this.focusChanged = global.display.connect('notify::focus-window', () => {
            if (this.options.follow && global.display.focus_window && global.display.focus_window.get_monitor() !== this.focusIndex)
                this.rebuild();
        });
        this.monitors = Main.layoutManager.connect('monitors-changed', () => this.rebuild());
        this.watch = Gio.bus_watch_name(Gio.BusType.SESSION, bus, Gio.BusNameWatcherFlags.NONE,
            () => {this.connected = true; this.present();}, () => {
                this.connected = false;
                this.showRims([]);
                this.pulse = 0;
                this.light(0);
                this.stopTimer();
            });
        this.subscription = Gio.DBus.session.signal_subscribe(bus,bus,null,path,null,
            Gio.DBusSignalFlags.NONE, (_conn,_sender,_path,_iface,name,args) => {
                if (this.errors >= 3) return;
                try {
                    if (this.options.frames && (name === 'Rhythm' || name === 'Spectrum')) return;
                    if (name === 'Rhythm') this.pulse = args.deepUnpack()[1];
                    if (name === 'Spectrum' && this.options.mode === 'Music') {
                        const level = args.deepUnpack()[1];
                        this.light(level > .012 ? .18 + .4*level + .36*this.pulse : 0);
                    }
                    if (name === 'PaletteChanged') {
                        const [data] = args.deepUnpack();
                        const palette=JSON.parse(data.json.unpack());
                        const color = palette.glow_core;
                        const opts = JSON.parse(data.settings.unpack());
                        if (!/^#[a-f0-9]{6}$/i.test(color) || !Array.isArray(opts.edges)) return;
                        if (opts.colors && (!Array.isArray(opts.colors) || opts.colors.length !== 2 ||
                                !opts.colors.every(v => /^#[a-f0-9]{6}$/i.test(v)))) return;
                        if (!opts.colors && !opts.solid && /^#[a-f0-9]{6}$/i.test(palette.glow_halo))
                            opts.colors=[color,palette.glow_halo];
                        this.options = opts;
                        this.color = color;
                        this.rebuild();
                        this.updateMode();
                    }
                } catch (e) {
                    if (++this.errors >= 3) this.clear();
                    console.error(e);
                }
            });
    }

    attachPlayer(owner) {
        this.detachPlayer();
        if (this.connected) this.present();
        this.actions = Gio.DBusActionGroup.get(Gio.DBus.session, owner, '/org/example/Halo1/Window');
        this.handlers = ['action-added', 'action-removed', 'action-state-changed'].map(signal =>
            this.actions.connect(signal, () => this.populate()));
        this.populate();
    }

    detachPlayer() {
        for (const id of this.handlers ?? []) this.actions.disconnect(id);
        this.handlers = [];
        this.setLine('');
        this.actions = null;
        this.indicator.hide();
        this.indicator.menu.removeAll();
        this.showRims([]);
        this.clearCaptions();
        this.stopTimer();
        this.light(0);
    }

    populate() {
        const menu = this.indicator.menu;
        menu.removeAll();
        if (!this.actions.has_action('listening')) {
            this.indicator.hide();
            return;
        }
        const add = (label, value, action = 'listening') => menu.addAction(label, () => {
            this.actions?.activate_action(action, new GLib.Variant('s', value));
        });
        add('Show Halo', 'Show');
        add('Preview lyric styles…', 'Styles');
        add('Toggle karaoke', 'Karaoke');
        const pins = this.actions.get_action_state('lyric-layout')?.deepUnpack() ?? [];
        if (pins.length) {
            menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('Pinned layouts'));
            for (const name of pins) add(name, name, 'lyric-layout');
        }
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        add('Previous track', 'Previous');
        add('Play or pause', 'PlayPause');
        add('Next track', 'Next');
        this.indicator.show();
    }

    setLine(text) {
        if (this.panelExpiry) GLib.Source.remove(this.panelExpiry);
        this.panelExpiry = 0;
        if (Main.sessionMode.isLocked || Main.sessionMode.isGreeter) text = '';
        this.line.set_text(text.slice(0, 250));
        this.line.visible = Boolean(text);
        if (text) this.panelExpiry = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 2600, () => {
            this.panelExpiry = 0;
            this.setLine('');
            return GLib.SOURCE_REMOVE;
        });
    }

    clearCaptions() {
        if (this.expiry) GLib.Source.remove(this.expiry);
        this.expiry = 0;
        for (const label of this.captions) {
            Main.layoutManager.removeChrome(label);
            label.destroy();
        }
        this.captions = [];
    }

    showCaption(text, display) {
        if (!text || Main.sessionMode.isLocked || Main.sessionMode.isGreeter) {
            this.clearCaptions();
            return;
        }
        if (this.captionDisplay !== display) this.clearCaptions();
        this.captionDisplay = display;
        if (!this.captions.length) {
            for (const [i, m] of Main.layoutManager.monitors.entries()) {
                if (this.options.follow ? i !== this.focusIndex : display && i + 1 !== display) continue;
                const label = new St.Label({reactive:false, can_focus:false,
                    style:'color:white; background-color:rgba(9,10,19,0.8); border-radius:18px; padding:12px 24px; font-size:22px; font-weight:bold;'});
                label.set_position(m.x + Math.round(m.width*.15), m.y + Math.round(m.height*.82));
                label.set_width(Math.round(m.width*.7));
                label.clutter_text.set_x_align(Clutter.ActorAlign.CENTER);
                label.clutter_text.set_line_alignment(1);
                Main.layoutManager.addTopChrome(label, {affectsInputRegion:false, affectsStruts:false, trackFullscreen:true});
                this.captions.push(label);
            }
        }
        for (const label of this.captions) label.set_text(text.slice(0, 500));
        if (this.expiry) GLib.Source.remove(this.expiry);
        this.expiry = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 2600, () => {
            this.expiry = 0;
            this.clearCaptions();
            return GLib.SOURCE_REMOVE;
        });
    }

    stopTimer() {
        if (this.ambientTimer) GLib.Source.remove(this.ambientTimer);
        this.ambientTimer = 0;
    }

    updateMode() {
        this.stopTimer();
        if (this.options.frames) {this.showRims(this.rimSources);return;}
        if (!this.options.enabled || this.options.mode === 'Music') {
            this.light(0);
            return;
        }
        this.light(.48);
        if (this.options.mode === 'Still' || this.options.comfort) return;
        this.ambientTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 80, () => {
            const speed = this.options.mode === 'Idle' ? .28 : 1.28;
            this.light(.48+.19*Math.sin(GLib.get_monotonic_time()*1e-6*speed));
            return GLib.SOURCE_CONTINUE;
        });
    }

    present() {
        Gio.DBus.session.call(bus,path,bus,'PresenterReady',null,null,
            Gio.DBusCallFlags.NO_AUTO_START,1000,null,null);
    }

    clear() {
        for (const actor of this.actors) {
            Main.layoutManager.removeChrome(actor);
            actor.destroy();
        }
        this.actors = [];
    }

    showRims(sources) {
        this.rimSources = sources;
        if (!this.options.frames) return;
        const on = this.connected && this.options.enabled && sources.length > 0 && !Main.sessionMode.isLocked;
        for (const actor of this.actors) {
            actor.opacity = on ? 255 : 0;
            if (on) actor.queue_repaint();
        }
    }

    paintRim(area) {
        const c = area.get_context();
        try {
            const [w,h]=area.get_surface_size();
            const side=area.haloEdge;
            const length=side%2 ? h:w;
            const width=side%2 ? w:h;
            c.translate([0,w,w,0][side],[0,0,h,h][side]);
            c.rotate(side * Math.PI / 2);
            for (const [i,x,r,d,red,green,blue,alpha] of this.rimSources) {
                if (i!==side || d<=0 || d>1 || r===0 || Math.abs(r)>1 || Math.abs(x)>2 ||
                    ![x,r,d,red,green,blue,alpha].every(Number.isFinite)) continue;
                const depth=Math.max(1,d*width);
                const linear=r<0;
                c.save();
                let g;
                if (linear) {
                    g = new Cairo.LinearGradient(0,0,0,depth);
                    c.rectangle(0,0,length,depth);
                } else {
                    c.translate(x*length,0);
                    c.scale(r*length,depth);
                    g = new Cairo.RadialGradient(0,0,0,0,0,1);
                    c.rectangle(-1,0,2,1);
                }
                for (const [stop,f] of [[0,1],[linear?.22:.34,.56],[.72,.09],[1,0]])
                    g.addColorStopRGBA(stop,red,green,blue,Math.min(1,Math.max(0,alpha))*f);
                c.setSource(g);
                c.fill();
                c.restore();
            }
        } finally {
            c.$dispose();
        }
    }

    rebuild() {
        this.clearCaptions();
        this.clear();
        this.focusIndex = global.display.focus_window?.get_monitor() ?? Main.layoutManager.primaryIndex;
        for (const [index,m] of Main.layoutManager.monitors.entries()) {
            if (this.options.follow ? index !== this.focusIndex :
                this.options.display && index+1 !== this.options.display) continue;
            const scale = Math.max(.01,Math.min(.08,Number(this.options.thickness)||.03));
            const width = Math.round(Math.min(m.width,m.height)*scale);
            for (const side of sides.filter(s => this.options.edges.includes(s))) {
                const vertical = side==='left'||side==='right';
                const reverse = side==='right'||side==='bottom';
                if (this.options.frames) {
                    const a = new St.DrawingArea({reactive:false,can_focus:false,opacity:0});
                    a.haloEdge=sides.indexOf(side);
                    a.connect('repaint', area => this.paintRim(area));
                    a.set_position(m.x+(side==='right'?m.width-width:0),m.y+(side==='bottom'?m.height-width:0));
                    a.set_size(vertical?width:m.width,vertical?m.height:width);
                    Main.layoutManager.addTopChrome(a,{affectsInputRegion:false,affectsStruts:false,trackFullscreen:!this.options.fullscreen});
                    this.actors.push(a);
                    continue;
                }
                for (const size of [width,2]) {
                    const a = new St.Widget({reactive:false,can_focus:false,opacity:0});
                    a.set_position(m.x+(side==='right'?m.width-size:0),m.y+(side==='bottom'?m.height-size:0));
                    a.set_size(vertical?size:m.width,vertical?m.height:size);
                    const tint = this.options.colors?.[reverse ? 1 : 0] ?? this.color;
                    a.set_style(`background-gradient-direction: ${vertical?'horizontal':'vertical'};
                        background-gradient-start: ${reverse?'transparent':tint};
                        background-gradient-end: ${reverse?tint:'transparent'};`);
                    a.haloWeight = Math.max(0,Math.min(1,Number(size===2?this.options.core:this.options.halo)||0));
                    Main.layoutManager.addTopChrome(a,{affectsInputRegion:false,affectsStruts:false,trackFullscreen:true});
                    this.actors.push(a);
                }
            }
        }
        if (this.options.frames) this.showRims(this.rimSources);
        else this.light(this.level);
    }

    light(value) {
        this.level = Math.min(1,Math.max(0,value||0));
        const comfort = this.options.comfort || !St.Settings.get().enable_animations;
        const gain = Math.min(1,Math.max(0,Number(this.options.gain ?? .7)));
        const visible = this.connected && this.options.enabled && this.level > .01;
        for (const a of this.actors)
            a.opacity = visible ? Math.round(a.haloWeight*gain*(comfort ? 64 : 202*this.level)) : 0;
    }

    disable() {
        if (this.drawTimer) GLib.Source.remove(this.drawTimer);
        this.pendingRim = null;
        GLib.Source.remove(this.staleTimer);
        Gio.DBus.session.signal_unsubscribe(this.rimSignal);
        Gio.bus_unwatch_name(this.appWatch);
        this.detachPlayer();
        Gio.DBus.session.signal_unsubscribe(this.lineSignal);
        this.indicator.destroy();
        Gio.DBus.session.signal_unsubscribe(this.captionSignal);
        Main.sessionMode.disconnect(this.sessionChanged);
        this.clearCaptions();
        this.stopTimer();
        Gio.bus_unwatch_name(this.watch);
        Gio.DBus.session.signal_unsubscribe(this.subscription);
        global.display.disconnect(this.focusChanged);
        Main.layoutManager.disconnect(this.monitors);
        this.clear();
        this.options = null;
    }
}

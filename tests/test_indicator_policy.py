"""Host-side checks of the actual indicator callback bodies (no Zephyr SDK needed)."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'modules/zmk-rgbled-widget/src/widget.c'


def function(source, name):
    # Skip forward declarations when locating the implementation.
    import re
    match = re.search(r'static (?:int|void) ' + name + r'\([^;]*?\) \{', source)
    start = match.start()
    opening = source.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


class IndicatorPolicy(unittest.TestCase):
    def test_connection_events(self):
        source = SOURCE.read_text()
        callbacks = '\n'.join(function(source, name) for name in (
            'led_output_listener_cb', 'wake_check_cb', 'indicate_connectivity_cb'))
        harness = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define ZMK_ACTIVITY_ACTIVE 0
#define ZMK_ACTIVITY_IDLE 1
struct k_work { int unused; };
struct k_work_delayable { int unused; };
typedef int zmk_event_t;
static bool initialized = true, quiet_wake, connected;
static int current_activity_state, last_profile, profile, indications;
static int64_t wake_deadline, now;
static struct k_work_delayable wake_check_work;
static int indicator_profile(void) { return profile; }
static int64_t k_uptime_get(void) { return now; }
static void k_work_cancel_delayable(struct k_work_delayable *w) { (void)w; }
static bool indicator_connection_ready(void) { return connected; }
static void indicate_connectivity(void) { indications++; }
static void indicate_connectivity_internal(void) { indications++; }
'''
        scenarios = r'''
int main(void) {
    // Successful wake reconnect is silent, including its queued callback.
    quiet_wake = true; wake_deadline = 5000; now = 1000;
    connected = true;
    led_output_listener_cb(NULL); indicate_connectivity_cb(NULL);
    assert(indications == 0);
    now = 5000; wake_check_cb(NULL);
    assert(!quiet_wake && indications == 0);
    // Active connection loss is not hidden after successful wake.
    connected = false; led_output_listener_cb(NULL);
    assert(indications == 1);
    // An unresolved wake reconnect shows the normal indication at timeout.
    quiet_wake = true; wake_deadline = 10000; now = 10000;
    wake_check_cb(NULL); assert(indications == 2 && !quiet_wake);
    // Intentional profile switch bypasses the wake grace.
    quiet_wake = true; wake_deadline = 20000; now = 11000; profile = 1;
    led_output_listener_cb(NULL); assert(indications == 3 && !quiet_wake);
    // Idle connection events and stale animation callbacks remain dark.
    current_activity_state = ZMK_ACTIVITY_IDLE; quiet_wake = true;
    led_output_listener_cb(NULL); wake_check_cb(NULL); indicate_connectivity_cb(NULL);
    assert(indications == 3);
    // Boot/active callbacks still display normal animations.
    current_activity_state = ZMK_ACTIVITY_ACTIVE; quiet_wake = false;
    indicate_connectivity_cb(NULL); assert(indications == 4);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            cfile = Path(directory) / 'policy.c'
            exe = Path(directory) / 'policy'
            cfile.write_text(harness + callbacks + scenarios)
            subprocess.run(['cc', '-std=c99', '-Wall', '-Werror', str(cfile), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


    def test_charging_while_idle(self):
        source = SOURCE.read_text()
        callbacks = '\n'.join(function(source, name) for name in (
            'led_battery_listener_cb', 'led_activity_listener_cb'))
        harness = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define IS_ENABLED(x) x
#define CONFIG_RGBLED_WIDGET_WS2812 1
#define CONFIG_ZMK_SPLIT 0
#define CONFIG_ZMK_SPLIT_ROLE_CENTRAL 1
#define CONFIG_ZMK_BATTERY_REPORTING 1
#define CONFIG_RGBLED_WIDGET_LED_COUNT 2
#define CONFIG_RGBLED_WIDGET_BATTERY_LEVEL_LOW 20
#define CONFIG_RGBLED_WIDGET_WAKE_GRACE_MS 5000
#define SHOW_LAYER_COLORS 0
#define ZMK_ACTIVITY_ACTIVE 0
#define ZMK_ACTIVITY_IDLE 1
#define ZMK_ACTIVITY_SLEEP 2
#define STATUS_BATTERY 1
#define STATUS_CUSTOM 2
#define PRIORITY_AMBIENT 9
#define ANIM_STATIC 0
#define K_FOREVER 0
#define K_MSEC(x) x
#define LOG_INF(...) ((void)0)
struct k_work_delayable {int x;};
struct led_rgb {int r,g,b;};
struct led_state {
 int current_color,base_color,status_type,priority,share_end_time,share_timeout_ms;
 bool is_shared,is_persistent;
 struct {int type;} anim;
};
struct zmk_activity_state_changed {int state;};
struct zmk_battery_state_changed {uint8_t state_of_charge;};
typedef struct {int kind; struct zmk_activity_state_changed activity;
 struct zmk_battery_state_changed battery;} zmk_event_t;
static bool initialized=true,quiet_wake,powered,ext_power_is_on=true;
static bool led_timeout_work_ready=true,strip_cache_valid=true;
static int current_activity_state=ZMK_ACTIVITY_IDLE,indications,schedules,power_offs;
static int64_t wake_deadline;
static uint8_t last_valid_battery_level;
static int ws2812_mutex;
static void *ext_power_dev=(void*)1;
static struct k_work_delayable wake_check_work,indicate_connectivity_work,led_timeout_work,ext_power_off_work;
static struct led_rgb led_colors[2];
static struct led_state led_states[2];
static void *as_zmk_usb_conn_state_changed(const zmk_event_t *e) {return e->kind==1?(void*)e:NULL;}
static struct zmk_battery_state_changed *as_zmk_battery_state_changed(const zmk_event_t *e) {
 return e->kind==2?(struct zmk_battery_state_changed*)&e->battery:NULL;}
static struct zmk_activity_state_changed *as_zmk_activity_state_changed(const zmk_event_t *e) {
 return e->kind==3?(struct zmk_activity_state_changed*)&e->activity:NULL;}
static bool zmk_usb_is_powered(void) {return powered;}
static void indicate_battery(void) {indications++;}
static uint8_t get_local_battery_level(void) {return 50;}
static int64_t k_uptime_get(void) {return 0;}
static void k_work_cancel_delayable(struct k_work_delayable *w) {(void)w;}
static void k_work_reschedule(struct k_work_delayable *w,int ms) {(void)w;(void)ms;}
static void k_mutex_lock(int *m,int t) {(void)m;(void)t;}
static void k_mutex_unlock(int *m) {(void)m;}
static void ws2812_update_strip_locked(void) {}
static bool ws2812_strip_can_power_off_locked(void) {
 for(int i=0;i<2;i++) if(led_states[i].anim.type!=ANIM_STATIC || led_colors[i].r) return false;
 return true;}
static void ext_power_disable(void *d) {(void)d;power_offs++;}
static void schedule_led_update(void) {schedules++;}
"""
        scenarios = r"""
int main(void) {
 zmk_event_t usb={.kind=1},battery={.kind=2,.battery={.state_of_charge=50}};
 zmk_event_t idle={.kind=3,.activity={.state=ZMK_ACTIVITY_IDLE}};
 // USB attachment while idle immediately starts charging indication.
 powered=true; led_battery_listener_cb(&usb); assert(indications==1);
 // Idle battery updates continue charging indication.
 led_battery_listener_cb(&battery); assert(indications==2);
 // Preserve the charging animation, clear connection LED, keep power/scheduler.
 led_states[0].status_type=STATUS_BATTERY; led_states[0].anim.type=1;
 led_colors[0].r=64; led_colors[1].r=64;
 led_activity_listener_cb(&idle);
 assert(led_states[0].anim.type==1 && led_colors[0].r==64);
 assert(led_colors[1].r==0 && power_offs==0 && schedules==1);
 // USB removal while idle still invokes battery cleanup.
 powered=false; led_battery_listener_cb(&usb); assert(indications==3);
 // Ordinary healthy battery updates while idle stay silent.
 led_battery_listener_cb(&battery); assert(indications==3);
 // With USB removed, idle clears all LEDs and can turn off the rail.
 led_activity_listener_cb(&idle);
 assert(led_colors[0].r==0 && power_offs==1);
 return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            cfile = Path(directory) / 'charging.c'
            exe = Path(directory) / 'charging'
            cfile.write_text(harness + callbacks + scenarios)
            subprocess.run(['cc', '-std=c99', '-Wall', '-Werror', str(cfile), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    unittest.main()

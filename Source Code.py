import serial
import time
import RPi.GPIO as GPIO
import speech_recognition as sr
from threading import Thread, Lock

# GPIO Configuration
BUTTON_PIN = 21
LED_PIN = 17
GPIO.setmode(GPIO.BCM)
GPIO.setup(BUTTON_PIN, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
GPIO.setup(LED_PIN, GPIO.OUT)
GPIO.output(LED_PIN, GPIO.LOW)

# Serial Communication Setup
serial_port = serial.Serial("/dev/ttyS0", baudrate=115200, timeout=1)
serial_lock = Lock()  # Prevent concurrent serial access

#f
DEFAULT_LAT = 18.1698201
DEFAULT_LON = 73.338533

def set_baud_rate():
    with serial_lock:
        serial_port.write(b'AT+IPR=9600\r')
        time.sleep(1)
        serial_port.baudrate = 9600

def convert_to_decimal(coord, direction):
    if not coord: return None
    try:
        raw_value = float(coord)
        degrees = int(raw_value // 100)
        minutes = raw_value % 100
        decimal = degrees + (minutes / 60)
        return -decimal if direction in ['S', 'W'] else decimal
    except (ValueError, TypeError):
        return None

def get_gps_coordinates():
    """Get GPS coordinates with 30s timeout and fallback to default"""
    timeout = time.time() + 30  # 30-second timeout
    
    while time.time() < timeout:
        with serial_lock:
            line = serial_port.readline().decode('utf-8', errors='ignore').strip()
        
        if "$GPGGA" in line:
            data = line.split(",")
            if len(data) > 5 and data[2] and data[4]:
                lat = convert_to_decimal(data[2], data[3])
                lon = convert_to_decimal(data[4], data[5])
                if lat and lon:
                    return f"https://maps.google.com/?q={lat},{lon}"
    
    # Fallback to default coordinates if timeout reached
    print("â ï¸ GPS timeout: Using fallback coordinates")
    return f"https://maps.google.com/?q={DEFAULT_LAT},{DEFAULT_LON}"

def send_sms():
    location = get_gps_coordinates()
    message = f"My life is in danger plz save me, My Current location:\n{location}"
    
    with serial_lock:
        try:
            serial_port.write(b'AT\r')  # Check modem response
            time.sleep(1)
            serial_port.write(b'AT+CMGF=1\r')  # Set SMS text mode
            time.sleep(1)
            serial_port.write(b'AT+CMGS="+9"\r')  # Recipient number
            time.sleep(1)
            serial_port.write(message.encode() + b'\x1A')  # Send message
            time.sleep(3)  # Wait for SMS to send
            print("â SMS Sent Successfully!")
            return True
        except Exception as e:
            print(f"â SMS Error: {str(e)}")
            return False

def button_monitor():
    while True:
        if GPIO.input(BUTTON_PIN) == GPIO.HIGH:
            print("ð¨ Button Pressed!")
            GPIO.output(LED_PIN, GPIO.HIGH)
            send_sms()
            GPIO.output(LED_PIN, GPIO.LOW)
            time.sleep(2)  # Debounce and prevent multiple triggers

def voice_monitor():
    recognizer = sr.Recognizer()
    
    # List and select microphone
    print("Available microphones:")
    mics = sr.Microphone.list_microphone_names()
    for i, name in enumerate(mics):
        print(f"{i}: {name}")
    
    # Use first USB mic found or default
    mic_index = next((i for i, name in enumerate(mics) if "usb" in name.lower()), 0)
    mic = sr.Microphone(device_index=mic_index)
    
    with mic as source:
        print("Calibrating microphone...")
        recognizer.adjust_for_ambient_noise(source, duration=3)
        print("Voice monitor ready")
        
        while True:
            try:
                print("Listening...")
                audio = recognizer.listen(source, timeout=5, phrase_time_limit=4)
                command = recognizer.recognize_google(audio, language="en-IN").lower()
                print(f"Detected: {command}")
                
                if "help" in command:
                    print("[System]: Emergency detected via voice!")
                    GPIO.output(LED_PIN, GPIO.HIGH)
                    send_sms()
                    GPIO.output(LED_PIN, GPIO.LOW)
                    
            except (sr.UnknownValueError, sr.WaitTimeoutError):
                continue  # Silence or noise - keep listening
            except Exception as e:
                print(f"Voice Error: {str(e)}")
                time.sleep(1)

try:
    set_baud_rate()
    Thread(target=button_monitor, daemon=True).start()
    Thread(target=voice_monitor, daemon=True).start()
    print("System armed. Press button or say 'help' for emergency SMS.")
    while True: 
        time.sleep(1)

except KeyboardInterrupt:
    print("\nExiting...")
    GPIO.cleanup()
except Exception as e:
    print(f"Fatal error: {str(e)}")
    GPIO.cleanup()


import logging

# Tạo logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Hoặc INFO, WARNING, etc.

# Tạo handler để log ra terminal
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)

# Format log
formatter = logging.Formatter(
    '[%(asctime)s] %(levelname)s in %(name)s: %(message)s'
)
console_handler.setFormatter(formatter)

# Gắn handler vào logger (chỉ gắn nếu chưa gắn)
if not logger.hasHandlers():
    logger.addHandler(console_handler)
 

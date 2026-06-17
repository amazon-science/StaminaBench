#!/bin/bash
# Run comprehensive error message testing

# Change to project root
cd "$(dirname "$0")/../../../../.."

echo "Running error message testing from: $(pwd)"
echo ""

# Run the test
python benchmarks/restful_server_generation/tests/error_message_testing/test_error_messages.py

# Save exit code
exit_code=$?

# Print location of output file
if [ -f "all_error_messages.txt" ]; then
    echo ""
    echo "Output saved to: $(pwd)/all_error_messages.txt"
    echo "File size: $(wc -l < all_error_messages.txt) lines"
fi

exit $exit_code

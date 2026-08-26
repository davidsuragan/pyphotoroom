import os
from src.remove_bg import BackgroundRemover


def main():
    # Initialize the background remover
    remover = BackgroundRemover()

    input_image = "test.jpg"
    output_image = "result_no_bg.png"

    if os.path.exists(input_image):
        print(f"Starting background removal for: {input_image}")
        success = remover.remove_background(
            input_image=input_image,
            output_image=output_image
        )
        if success:
            print("Completed successfully!")
        else:
            print("Background removal failed.")
    else:
        print(f"Please provide an input image '{input_image}' in the root directory to test.")


if __name__ == "__main__":
    main()

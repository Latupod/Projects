In this directory is a project I have undertaken to reinforce my self study in Neural Networks

NB: There is a dataset to extend this project to a CNN, but for now I will just be creating a standard NN from scratch

To reinforce my practical knowledge I plan to create a neural network from 'scratch' without using any dedicated libraries (such as PyTorch)

The main (and ideally only) library I will use is the numpy library to allow me to carry out matrix multiplications. Technically I could probably do this without any modules, but this creates unecessary work when I can just use the numppy module to speed up these mathetatical procedures instead of looping on arrays for each item.

My Personal Guide / Walkthrough:
    (I will use this to help guide myself through the process and describe my thoughts as I complete this project)
    (Please do not take my notes as gospel, all my notes here are from my own memory and not from any formal education in a university module or otherwise. This is all information from my own independant research so there may be errors in some places)

    Neural Networks are made of layers
    Layers are made of neurons
    Neurons are a node that complete multiplicaiton processes using an input, weight and bias
    
    So neurons are the first most basic thing to develop and create
    This can be done quite simply by creating forward pass logic that takes a weight and multiplies it by the input and adds the bias
    
    Over a whole layer there will be some k number of neurons, so to perform a forward pass on one layer efficiently we can consider the total shape of our layers from input to output. 
    Say we have x inputs (examples) with m features (variables). The shape of our input then would be (x,m)
    Our final prediction should have x outputs as well (and usually one feature as our finalised value)

    Our weights are what we multiply with each input, so the shape of our layer weight should be (m,units) where units is the number of neurons in the next layer (as we need to do a pass from each layer to the next)

    The bias is what we add to the result of the weight and input product, so this shape is the same as the output we just stated above (m,units)
    -------------------------------------------------------------------------------------------------------
    Such using numpy we can do this with a dot product for the forward pass between layers, to efficiently encode all our weights inputs and biases into an array and complete the pass in one simple line - Inputs @ Weights + Bias

    We also need an activation function to stop outputs in each layer from growing out exponentially out of control, as otherwise our final prediction will be drastically wrong and uninterpretable

    For this I will use the sigmoid function that squashes all values between the interval of 0 to 1. Other easy alternatives I could have used is ReLu but I have simply chosen sigmoid by personal preference.

    Next after completing a forward pass, we need a backwards pass (backpropogation) so that our network or neurons more specfically can 'learn' and adjust its weights and bias to better predict the correct result.
    I will be using a binary cross-entropy as a measure of loss here which will be:
        -(y log x + (1 - y) log(1 - x))
        for a target y and prediciton x
    The other thing to consider in backpropogation is the derivative of our sigmoid (as the final goal and to be honest the real problem of a neural network is just one big calculus problem of maximising/ optimising the encodings of our neurons to best make non-linear predictions on an input)

    Since we have chosen our activation function to be sigmoid (z), our derivative to consider is 1 / (1-x)
    We also need to add a learning rate/step to describe by how much our neurons should be allowed to change (too big a change can overshoot and too little can take too long to learn)

Last Updated: 27/11/2026


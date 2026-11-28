import numpy as np

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def linear(X,W,b):
    return np.dot(X,W) + b

if __name__ == "__main__":
    W = [[0.5, -0.2],
        [0.1,  0.3]]
    b = [0.1, 
        -0.1]

    x = np.array([[0.0,0.0], 
                [0.0,1.0], 
                [1.0,0.0], 
                [1.0,1.0]])
    y = np.array([0.0, 
                1.0, 
                1.0, 
                0.0])

    print(f'x shape is: {x.shape}')
    print(f'y shape is: {y.shape}')
    print(f'W shape is: {np.array(W).shape}')
    print(f'b shape is: {np.array(b).shape}')
    print(f'--------------------------------')
    output = linear(x,W,b)
    np.set_printoptions(suppress=True, precision=4)
    print(f'Linear output is: \n {output}')
    print(f'Sigmoid of the row [0.6,-0.3] is: \n {sigmoid(output[2])}')
